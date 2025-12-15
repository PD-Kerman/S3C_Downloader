"""
Async file writer for parallel downloads.

Uses a dedicated writer thread that consumes from a queue.
Workers put (offset, data) into queue, writer thread writes to disk.
"""

import asyncio
import os
import queue
import threading
from pathlib import Path


class FileWriter:
    """
    Async file writer with dedicated writer thread.

    Workers call `write_chunk()` which queues the write.
    A background thread processes the queue and does actual I/O.
    This keeps the event loop free while disk I/O happens.
    """

    def __init__(self, path: Path | str, total_size: int):
        self.path = Path(path)
        self.total_size = total_size
        self._fd: int | None = None
        self._queue: queue.Queue[tuple[int, bytes | bytearray] | None] = queue.Queue()
        self._writer_thread: threading.Thread | None = None
        self._error: Exception | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    async def __aenter__(self) -> "FileWriter":
        await self.open()
        return self

    async def __aexit__(self, *args) -> None:
        await self.close()

    async def open(self) -> None:
        """Open file, pre-allocate, and start writer thread."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._loop = asyncio.get_running_loop()

        # Open file with low-level API
        flags = os.O_RDWR | os.O_CREAT | os.O_TRUNC
        if hasattr(os, "O_BINARY"):  # Windows
            flags |= os.O_BINARY

        self._fd = os.open(str(self.path), flags)

        # Pre-allocate
        os.ftruncate(self._fd, self.total_size)

        # Start writer thread
        self._writer_thread = threading.Thread(target=self._writer_loop, daemon=True)
        self._writer_thread.start()

    async def close(self) -> None:
        """Signal writer to stop and wait for completion."""
        if self._writer_thread is not None:
            # Send stop signal
            self._queue.put(None)
            # Wait for thread to finish (in thread pool to not block event loop)
            await asyncio.to_thread(self._writer_thread.join)
            self._writer_thread = None

        if self._fd is not None:
            os.close(self._fd)
            self._fd = None

        # Re-raise any error from writer
        if self._error is not None:
            raise self._error

    async def write_chunk(self, offset: int, data: bytes | bytearray) -> None:
        """
        Queue a chunk for writing.

        Non-blocking - just puts into queue.
        """
        if self._error is not None:
            raise self._error
        # queue.Queue.put is thread-safe and fast
        self._queue.put((offset, data))

    def _writer_loop(self) -> None:
        """Background thread that processes write queue."""
        try:
            while True:
                item = self._queue.get()

                # None = stop signal
                if item is None:
                    break

                offset, data = item
                self._do_write(offset, data)

        except Exception as e:
            self._error = e

    def _do_write(self, offset: int, data: bytes | bytearray) -> None:
        """Actual sync write - called from writer thread."""
        if self._fd is None:
            return

        # Use pwrite if available (atomic positional write)
        if hasattr(os, "pwrite"):
            os.pwrite(self._fd, data, offset)
        else:
            # Windows: seek + write
            os.lseek(self._fd, offset, os.SEEK_SET)
            os.write(self._fd, data)
