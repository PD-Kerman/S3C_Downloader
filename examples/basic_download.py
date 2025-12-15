"""
Basic download example - demonstrates sync and async usage.
"""

import asyncio
from pathlib import Path

import s3impleclient as s3c


# Example URL (a small test file)
TEST_URL = "https://speed.hetzner.de/100MB.bin"
OUTPUT_DIR = Path("./downloads")


def example_sync_download():
    """Synchronous download example."""
    print("=== Sync Download Example ===")

    OUTPUT_DIR.mkdir(exist_ok=True)
    dest = OUTPUT_DIR / "test_sync.bin"

    result = s3c.download(
        url=TEST_URL,
        dest=dest,
        show_progress=True,
        progress_desc="Downloading (sync)",
    )

    if result.success:
        print(f"Success! Downloaded {result.total_bytes:,} bytes to {result.path}")
    else:
        print(f"Failed: {result.error}")


async def example_async_download():
    """Asynchronous download example."""
    print("\n=== Async Download Example ===")

    OUTPUT_DIR.mkdir(exist_ok=True)
    dest = OUTPUT_DIR / "test_async.bin"

    result = await s3c.download_async(
        url=TEST_URL,
        dest=dest,
        show_progress=True,
        progress_desc="Downloading (async)",
    )

    if result.success:
        print(f"Success! Downloaded {result.total_bytes:,} bytes to {result.path}")
    else:
        print(f"Failed: {result.error}")


async def example_multiple_downloads():
    """Download multiple files concurrently."""
    print("\n=== Multiple Concurrent Downloads ===")

    OUTPUT_DIR.mkdir(exist_ok=True)

    urls = [
        ("https://speed.hetzner.de/100MB.bin", "file1.bin"),
        ("https://speed.hetzner.de/100MB.bin", "file2.bin"),
    ]

    tasks = [
        s3c.download_async(
            url=url,
            dest=OUTPUT_DIR / filename,
            show_progress=True,
            progress_desc=filename,
        )
        for url, filename in urls
    ]

    results = await asyncio.gather(*tasks)

    for result in results:
        if result.success:
            print(f"Downloaded: {result.path}")
        else:
            print(f"Failed: {result.error}")


def example_custom_config():
    """Example with custom configuration."""
    print("\n=== Custom Configuration Example ===")

    # Configure with custom settings
    config = s3c.DownloadConfig(
        max_workers=16,  # More parallel connections
        chunk_size=5 * 1024 * 1024,  # 5MB chunks
        timeout=60.0,
    )
    s3c.configure(config)

    OUTPUT_DIR.mkdir(exist_ok=True)
    dest = OUTPUT_DIR / "test_custom.bin"

    result = s3c.download(
        url=TEST_URL,
        dest=dest,
        show_progress=True,
    )

    if result.success:
        print(f"Success! Downloaded {result.total_bytes:,} bytes")
    else:
        print(f"Failed: {result.error}")


if __name__ == "__main__":
    # Run sync example
    example_sync_download()

    # Run async examples
    asyncio.run(example_async_download())
    asyncio.run(example_multiple_downloads())

    # Custom config example
    example_custom_config()
