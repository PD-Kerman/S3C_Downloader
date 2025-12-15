"""
Example: Custom progress tracking with callbacks.
"""

import asyncio
from pathlib import Path

from s3impleclient import Downloader, DownloadConfig, CallbackProgressTracker


TEST_URL = "https://speed.hetzner.de/100MB.bin"
OUTPUT_DIR = Path("./downloads")


def simple_progress_callback(current: int, total: int):
    """Simple callback that prints progress."""
    if total > 0:
        percent = (current / total) * 100
        mb_current = current / (1024 * 1024)
        mb_total = total / (1024 * 1024)
        print(
            f"\rProgress: {mb_current:.1f}/{mb_total:.1f} MB ({percent:.1f}%)",
            end="",
            flush=True,
        )


async def example_callback_progress():
    """Download with custom progress callback."""
    print("=== Custom Progress Callback Example ===\n")

    OUTPUT_DIR.mkdir(exist_ok=True)
    dest = OUTPUT_DIR / "callback_test.bin"

    downloader = Downloader(DownloadConfig(max_workers=4))
    progress = CallbackProgressTracker(simple_progress_callback)

    result = await downloader.download_to_file_async(
        url=TEST_URL,
        dest=dest,
        progress_tracker=progress,
    )

    print()  # New line after progress

    if result.success:
        print(f"\nSuccess! Downloaded {result.total_bytes:,} bytes")
    else:
        print(f"\nFailed: {result.error}")


class RichProgressTracker:
    """Example of a more sophisticated progress tracker."""

    def __init__(self):
        self.total = 0
        self.current = 0
        self.bar_width = 40

    def set_total(self, total: int) -> None:
        self.total = total

    def update(self, n: int) -> None:
        self.current += n
        self._render()

    def _render(self):
        if self.total == 0:
            return

        percent = self.current / self.total
        filled = int(self.bar_width * percent)
        bar = "=" * filled + "-" * (self.bar_width - filled)
        speed_mb = self.current / (1024 * 1024)

        print(f"\r[{bar}] {percent*100:.1f}% ({speed_mb:.1f} MB)", end="", flush=True)

    def close(self) -> None:
        print()  # Final newline


async def example_custom_tracker():
    """Download with custom progress tracker class."""
    print("\n=== Custom Progress Tracker Class Example ===\n")

    OUTPUT_DIR.mkdir(exist_ok=True)
    dest = OUTPUT_DIR / "custom_tracker_test.bin"

    downloader = Downloader(DownloadConfig(max_workers=4))
    progress = RichProgressTracker()

    result = await downloader.download_to_file_async(
        url=TEST_URL,
        dest=dest,
        progress_tracker=progress,
    )

    if result.success:
        print(f"Success! Downloaded {result.total_bytes:,} bytes")
    else:
        print(f"Failed: {result.error}")


if __name__ == "__main__":
    asyncio.run(example_callback_progress())
    asyncio.run(example_custom_tracker())
