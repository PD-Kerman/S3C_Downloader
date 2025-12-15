"""
Patcher for HuggingFace Hub's http_get function.

Replaces the default single-stream download with S3impleClient's
pipelined parallel downloader for faster model downloads.
"""

import copy
from typing import Any, BinaryIO

from .download import DownloadConfig, Downloader, run_async
from .progress import TqdmProgressTracker


# Module state
_original_http_get = None
_is_patched = False


class _ExternalBarWrapper:
    """Wraps an external tqdm bar to match our ProgressTracker interface."""

    def __init__(self, bar):
        self._bar = bar

    def set_total(self, total: int) -> None:
        self._bar.total = total
        self._bar.refresh()

    def update(self, n: int) -> None:
        self._bar.update(n)

    def close(self) -> None:
        pass  # Don't close external bar


def _create_progress_tracker(
    displayed_filename: str | None,
    url: str,
    expected_size: int | None,
    resume_size: int,
    tqdm_class: type | None,
    external_bar: Any | None,
):
    """Create appropriate progress tracker."""
    if external_bar is not None:
        return _ExternalBarWrapper(external_bar)

    desc = displayed_filename or url
    if len(desc) > 40:
        desc = f"(...){desc[-40:]}"

    return TqdmProgressTracker(
        desc=desc,
        total=expected_size,
        initial=resume_size,
        tqdm_class=tqdm_class,
    )


def _create_patched_http_get(downloader: Downloader):
    """Create patched http_get function."""

    def patched_http_get(
        url: str,
        temp_file: BinaryIO,
        *,
        resume_size: int = 0,
        headers: dict[str, Any] | None = None,
        expected_size: int | None = None,
        displayed_filename: str | None = None,
        tqdm_class: type | None = None,
        _nb_retries: int = 5,
        _tqdm_bar: Any | None = None,
    ) -> None:
        """Patched http_get using S3impleClient's parallel downloader."""
        if expected_size is not None and resume_size == expected_size:
            return

        req_headers = copy.deepcopy(headers) if headers else {}
        progress = _create_progress_tracker(
            displayed_filename, url, expected_size, resume_size, tqdm_class, _tqdm_bar
        )

        try:
            downloaded = run_async(
                downloader.download_to_fileobj_async(
                    url=url,
                    fileobj=temp_file,
                    headers=req_headers,
                    expected_size=expected_size,
                    progress_tracker=progress,
                    resume_size=resume_size,
                )
            )

            if expected_size is not None and downloaded != expected_size:
                raise EnvironmentError(
                    f"Consistency check failed: file should be of size {expected_size} "
                    f"but has size {downloaded} ({displayed_filename or url}).\n"
                    "Please retry with `force_download=True`."
                )
        finally:
            progress.close()

    return patched_http_get


def patch_huggingface_hub(config: DownloadConfig | None = None) -> bool:
    """
    Patch huggingface_hub to use S3impleClient for downloads.

    Args:
        config: Optional download configuration

    Returns:
        True if patched successfully, False if already patched or module not found
    """
    global _original_http_get, _is_patched

    if _is_patched:
        return False

    try:
        from huggingface_hub import file_download
    except ImportError:
        return False

    _original_http_get = file_download.http_get
    file_download.http_get = _create_patched_http_get(Downloader(config))
    _is_patched = True

    return True


def unpatch_huggingface_hub() -> bool:
    """
    Restore original http_get function.

    Returns:
        True if unpatched successfully, False if not patched
    """
    global _original_http_get, _is_patched

    if not _is_patched or _original_http_get is None:
        return False

    try:
        from huggingface_hub import file_download
    except ImportError:
        return False

    file_download.http_get = _original_http_get
    _original_http_get = None
    _is_patched = False

    return True


def is_patched() -> bool:
    """Check if huggingface_hub is currently patched."""
    return _is_patched
