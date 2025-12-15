"""
Patcher for HuggingFace Hub's http_get function.
"""

import copy
from typing import Any, BinaryIO

from .download import Downloader, DownloadConfig, run_async
from .progress import TqdmProgressTracker


# Store original function for unpatch
_original_http_get = None
_is_patched = False


def _create_patched_http_get(downloader: Downloader):
    """Create a patched http_get function that uses our async downloader."""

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
        """
        Patched http_get that uses S3impleClient's async parallel downloader.

        This function maintains API compatibility with the original http_get
        while providing parallel download capabilities.
        """
        # Early return if already fully downloaded
        if expected_size is not None and resume_size == expected_size:
            return

        # Prepare headers
        req_headers = copy.deepcopy(headers) if headers else {}

        # Create progress tracker
        # If external tqdm bar provided, use it; otherwise create our own
        if _tqdm_bar is not None:
            # Wrap existing tqdm bar
            class ExternalBarTracker:
                def __init__(self, bar):
                    self._bar = bar

                def set_total(self, total: int) -> None:
                    self._bar.total = total
                    self._bar.refresh()

                def update(self, n: int) -> None:
                    self._bar.update(n)

                def close(self) -> None:
                    pass  # Don't close external bar

            progress = ExternalBarTracker(_tqdm_bar)
        else:
            # Create progress description
            desc = displayed_filename or url
            if len(desc) > 40:
                desc = f"(...){desc[-40:]}"

            progress = TqdmProgressTracker(
                desc=desc,
                total=expected_size,
                initial=resume_size,
                tqdm_class=tqdm_class,
            )

        try:
            # Run async download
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

            # Validate final size using returned value (file may be closed/reopened)
            if expected_size is not None and downloaded != expected_size:
                raise EnvironmentError(
                    f"Consistency check failed: file should be of size {expected_size} "
                    f"but has size {downloaded} ({displayed_filename or url}).\n"
                    "This is usually due to network issues while downloading the file. "
                    "Please retry with `force_download=True`."
                )
        finally:
            progress.close()

    return patched_http_get


def patch_huggingface_hub(config: DownloadConfig | None = None) -> bool:
    """
    Patch huggingface_hub's http_get function to use S3impleClient.

    Args:
        config: Optional download configuration

    Returns:
        True if patch was successful, False if already patched or module not found
    """
    global _original_http_get, _is_patched

    if _is_patched:
        return False

    try:
        from huggingface_hub import file_download
    except ImportError:
        return False

    # Store original
    _original_http_get = file_download.http_get

    # Create downloader and patched function
    downloader = Downloader(config)
    patched_fn = _create_patched_http_get(downloader)

    # Apply patch
    file_download.http_get = patched_fn
    _is_patched = True

    return True


def unpatch_huggingface_hub() -> bool:
    """
    Restore the original http_get function.

    Returns:
        True if unpatch was successful, False if not patched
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
