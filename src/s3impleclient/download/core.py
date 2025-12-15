"""
Core async downloader implementation with parallel range requests.

Uses pipelined parallel download + write:
- Large chunks (128MB) for disk writes
- Small chunks (4MB) for HTTP requests within each large chunk
- Pipeline: download chunk N+1 while writing chunk N
"""

import asyncio
from pathlib import Path
from typing import BinaryIO, Callable

import aiofiles
import httpx

from ..progress import ProgressTracker, NoopProgressTracker
from .config import DownloadConfig
from .result import DownloadResult, ShardInfo


class Downloader:
    """
    Async HTTP/S3 downloader with pipelined parallel downloads.

    Pipeline approach:
    1. Download large chunk (using parallel small chunk requests)
    2. While writing that chunk, start downloading next chunk
    3. Overlap I/O for maximum throughput
    """

    def __init__(self, config: DownloadConfig | None = None):
        self.config = config or DownloadConfig()

    async def probe_url(
        self,
        url: str,
        client: httpx.AsyncClient,
        headers: dict[str, str] | None = None,
    ) -> tuple[str, int | None, bool]:
        """
        Probe URL to get final URL (after redirects), content length, and range support.

        Returns:
            (final_url, content_length, supports_range)
        """
        req_headers = {**self.config.headers, **(headers or {})}

        response = await client.head(
            url,
            headers=req_headers,
            follow_redirects=self.config.follow_redirects,
        )
        response.raise_for_status()

        final_url = str(response.url)
        content_length: int | None = None
        supports_range = False

        if "content-length" in response.headers:
            content_length = int(response.headers["content-length"])

        accept_ranges = response.headers.get("accept-ranges", "").lower()
        if accept_ranges == "bytes":
            supports_range = True

        if not supports_range and content_length and content_length > 0:
            try:
                range_headers = {**req_headers, "Range": "bytes=0-0"}
                range_response = await client.head(
                    final_url,
                    headers=range_headers,
                    follow_redirects=False,
                )
                if range_response.status_code == 206:
                    supports_range = True
            except httpx.HTTPError:
                pass

        return final_url, content_length, supports_range

    def calculate_write_chunks(self, total_size: int) -> list[tuple[int, int]]:
        """Calculate large chunks for disk writes. Returns list of (start, end) inclusive."""
        write_size = self.config.write_chunk_size
        chunks: list[tuple[int, int]] = []
        offset = 0

        while offset < total_size:
            end = min(offset + write_size - 1, total_size - 1)
            chunks.append((offset, end))
            offset = end + 1

        return chunks

    def calculate_shards(
        self,
        start: int,
        end: int,
        chunk_size: int | None = None,
    ) -> list[ShardInfo]:
        """Calculate small HTTP request shards within a range."""
        chunk_size = chunk_size or self.config.chunk_size
        shards: list[ShardInfo] = []
        offset = start
        index = 0

        while offset <= end:
            shard_end = min(offset + chunk_size - 1, end)
            shards.append(
                ShardInfo(
                    index=index,
                    start=offset,
                    end=shard_end,
                )
            )
            offset = shard_end + 1
            index += 1

        return shards

    async def download_shard(
        self,
        url: str,
        shard: ShardInfo,
        client: httpx.AsyncClient,
        buffer: bytearray,
        buffer_offset: int,
        semaphore: asyncio.Semaphore,
        headers: dict[str, str] | None = None,
        progress_callback: Callable[[int], None] | None = None,
        max_retries: int | None = None,
    ) -> None:
        """Download a single small shard into buffer."""
        max_retries = (
            max_retries if max_retries is not None else self.config.max_retries
        )
        req_headers = {
            **self.config.headers,
            **(headers or {}),
            "Range": f"bytes={shard.start}-{shard.end}",
        }

        last_error: Exception | None = None

        for attempt in range(max_retries + 1):
            try:
                async with semaphore:
                    async with client.stream(
                        "GET",
                        url,
                        headers=req_headers,
                        follow_redirects=False,
                    ) as response:
                        response.raise_for_status()

                        # Write into buffer at correct position
                        # buffer_offset is the offset within the buffer (not file offset)
                        write_pos = buffer_offset + (shard.start - buffer_offset)
                        local_offset = shard.start - (
                            shard.start - buffer_offset + buffer_offset - buffer_offset
                        )
                        # Simpler: shard position relative to buffer start
                        buf_pos = shard.start - buffer_offset

                        async for chunk in response.aiter_bytes(
                            self.config.buffer_size
                        ):
                            buffer[buf_pos : buf_pos + len(chunk)] = chunk
                            buf_pos += len(chunk)
                            if progress_callback:
                                progress_callback(len(chunk))

                        expected_size = shard.end - shard.start + 1
                        downloaded = buf_pos - (shard.start - buffer_offset)
                        if downloaded != expected_size:
                            raise ValueError(
                                f"Shard {shard.index} size mismatch: "
                                f"expected {expected_size}, got {downloaded}"
                            )

                return

            except (httpx.HTTPError, httpx.StreamError, ValueError) as e:
                last_error = e
                if attempt < max_retries:
                    wait_time = min(2**attempt, 30)
                    await asyncio.sleep(wait_time)
                continue

        raise last_error or RuntimeError(f"Failed to download shard {shard.index}")

    async def download_write_chunk(
        self,
        url: str,
        client: httpx.AsyncClient,
        chunk_start: int,
        chunk_end: int,
        semaphore: asyncio.Semaphore,
        headers: dict[str, str] | None = None,
        progress_callback: Callable[[int], None] | None = None,
    ) -> bytearray:
        """Download a large chunk using parallel small requests. Returns buffer."""
        chunk_size = chunk_end - chunk_start + 1
        buffer = bytearray(chunk_size)
        shards = self.calculate_shards(chunk_start, chunk_end)

        tasks = [
            asyncio.create_task(
                self.download_shard(
                    url=url,
                    shard=shard,
                    client=client,
                    buffer=buffer,
                    buffer_offset=chunk_start,
                    semaphore=semaphore,
                    headers=headers,
                    progress_callback=progress_callback,
                )
            )
            for shard in shards
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        for result in results:
            if isinstance(result, Exception):
                raise result

        return buffer

    async def download_parallel_pipelined(
        self,
        url: str,
        client: httpx.AsyncClient,
        dest_path: Path | str,
        total_size: int,
        headers: dict[str, str] | None = None,
        progress_callback: Callable[[int], None] | None = None,
    ) -> int:
        """
        Download with pipelined parallel: download chunk N+1 while writing chunk N.
        """
        semaphore = asyncio.Semaphore(self.config.max_workers)
        write_chunks = self.calculate_write_chunks(total_size)

        if not write_chunks:
            return 0

        async with aiofiles.open(dest_path, "wb") as f:
            # Pre-allocate file
            await f.seek(total_size - 1)
            await f.write(b"\0")
            await f.seek(0)

            # Download first chunk
            current_chunk_idx = 0
            chunk_start, chunk_end = write_chunks[current_chunk_idx]
            current_buffer = await self.download_write_chunk(
                url=url,
                client=client,
                chunk_start=chunk_start,
                chunk_end=chunk_end,
                semaphore=semaphore,
                headers=headers,
                progress_callback=progress_callback,
            )

            # Pipeline: write current while downloading next
            while current_chunk_idx < len(write_chunks):
                chunk_start, chunk_end = write_chunks[current_chunk_idx]

                if current_chunk_idx + 1 < len(write_chunks):
                    # Start downloading next chunk while writing current
                    next_start, next_end = write_chunks[current_chunk_idx + 1]
                    download_task = asyncio.create_task(
                        self.download_write_chunk(
                            url=url,
                            client=client,
                            chunk_start=next_start,
                            chunk_end=next_end,
                            semaphore=semaphore,
                            headers=headers,
                            progress_callback=progress_callback,
                        )
                    )

                    # Write current chunk
                    await f.seek(chunk_start)
                    await f.write(current_buffer)

                    # Wait for next download to complete
                    current_buffer = await download_task
                else:
                    # Last chunk - just write
                    await f.seek(chunk_start)
                    await f.write(current_buffer)

                current_chunk_idx += 1

        return total_size

    async def download_single_stream(
        self,
        url: str,
        client: httpx.AsyncClient,
        output_file: BinaryIO,
        headers: dict[str, str] | None = None,
        progress_callback: Callable[[int], None] | None = None,
        expected_size: int | None = None,
    ) -> int:
        """Fallback single-stream download when range requests not supported."""
        req_headers = {**self.config.headers, **(headers or {})}
        total_downloaded = 0

        async with client.stream(
            "GET",
            url,
            headers=req_headers,
            follow_redirects=self.config.follow_redirects,
        ) as response:
            response.raise_for_status()

            async for chunk in response.aiter_bytes(self.config.buffer_size):
                output_file.write(chunk)
                total_downloaded += len(chunk)
                if progress_callback:
                    progress_callback(len(chunk))

        return total_downloaded

    async def download_parallel_to_fileobj(
        self,
        url: str,
        client: httpx.AsyncClient,
        output_file: BinaryIO,
        total_size: int,
        headers: dict[str, str] | None = None,
        progress_callback: Callable[[int], None] | None = None,
    ) -> int:
        """
        Download with pipeline to a file object (for HF patcher).
        """
        file_path = getattr(output_file, "name", None)

        if file_path:
            output_file.close()
            return await self.download_parallel_pipelined(
                url=url,
                client=client,
                dest_path=file_path,
                total_size=total_size,
                headers=headers,
                progress_callback=progress_callback,
            )
        else:
            # Fallback: download all to RAM then write
            semaphore = asyncio.Semaphore(self.config.max_workers)
            write_chunks = self.calculate_write_chunks(total_size)
            full_buffer = bytearray(total_size)

            for chunk_start, chunk_end in write_chunks:
                chunk_size = chunk_end - chunk_start + 1
                shards = self.calculate_shards(chunk_start, chunk_end)

                tasks = [
                    asyncio.create_task(
                        self.download_shard(
                            url=url,
                            shard=shard,
                            client=client,
                            buffer=full_buffer,
                            buffer_offset=0,  # Full buffer starts at 0
                            semaphore=semaphore,
                            headers=headers,
                            progress_callback=progress_callback,
                        )
                    )
                    for shard in shards
                ]

                results = await asyncio.gather(*tasks, return_exceptions=True)
                for result in results:
                    if isinstance(result, Exception):
                        raise result

            output_file.seek(0)
            output_file.truncate(total_size)
            output_file.write(full_buffer)

            return total_size

    async def download_to_file_async(
        self,
        url: str,
        dest: Path | str,
        headers: dict[str, str] | None = None,
        expected_size: int | None = None,
        progress_tracker: ProgressTracker | None = None,
        resume: bool = False,
    ) -> DownloadResult:
        """Download URL to file asynchronously."""
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)

        progress = progress_tracker or NoopProgressTracker()

        try:
            timeout = httpx.Timeout(self.config.timeout, read=self.config.timeout * 2)
            async with httpx.AsyncClient(timeout=timeout) as client:
                final_url, content_length, supports_range = await self.probe_url(
                    url, client, headers
                )

                total_size = expected_size or content_length

                if total_size:
                    progress.set_total(total_size)

                if (
                    supports_range
                    and total_size
                    and total_size > self.config.chunk_size
                ):
                    downloaded = await self.download_parallel_pipelined(
                        url=final_url,
                        client=client,
                        dest_path=dest,
                        total_size=total_size,
                        headers=headers,
                        progress_callback=progress.update,
                    )
                else:
                    with open(dest, "wb") as f:
                        downloaded = await self.download_single_stream(
                            url=final_url,
                            client=client,
                            output_file=f,
                            headers=headers,
                            progress_callback=progress.update,
                            expected_size=total_size,
                        )

                if expected_size and downloaded != expected_size:
                    raise ValueError(
                        f"Size mismatch: expected {expected_size}, got {downloaded}"
                    )

                return DownloadResult(
                    success=True,
                    path=dest,
                    total_bytes=downloaded,
                )

        except Exception as e:
            return DownloadResult(
                success=False,
                path=dest if dest.exists() else None,
                total_bytes=0,
                error=e,
            )
        finally:
            progress.close()

    async def download_to_fileobj_async(
        self,
        url: str,
        fileobj: BinaryIO,
        headers: dict[str, str] | None = None,
        expected_size: int | None = None,
        progress_tracker: ProgressTracker | None = None,
        resume_size: int = 0,
    ) -> int:
        """Download URL to file object asynchronously (for HF patcher)."""
        progress = progress_tracker or NoopProgressTracker()

        try:
            timeout = httpx.Timeout(self.config.timeout, read=self.config.timeout * 2)
            async with httpx.AsyncClient(timeout=timeout) as client:
                final_url, content_length, supports_range = await self.probe_url(
                    url, client, headers
                )

                total_size = expected_size or content_length
                remaining_size = (total_size - resume_size) if total_size else None

                if total_size:
                    progress.set_total(total_size)
                if resume_size:
                    progress.update(resume_size)

                use_parallel = (
                    supports_range
                    and remaining_size
                    and remaining_size > self.config.chunk_size
                    and resume_size == 0
                )

                if use_parallel:
                    downloaded = await self.download_parallel_to_fileobj(
                        url=final_url,
                        client=client,
                        output_file=fileobj,
                        total_size=remaining_size,
                        headers=headers,
                        progress_callback=progress.update,
                    )
                else:
                    req_headers = {**(headers or {})}
                    if resume_size > 0:
                        req_headers["Range"] = f"bytes={resume_size}-"

                    downloaded = await self.download_single_stream(
                        url=final_url,
                        client=client,
                        output_file=fileobj,
                        headers=req_headers,
                        progress_callback=progress.update,
                        expected_size=remaining_size,
                    )
                    downloaded += resume_size

                return downloaded

        finally:
            progress.close()
