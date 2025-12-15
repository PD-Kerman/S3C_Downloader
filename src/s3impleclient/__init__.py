"""
S3impleClient - A simple, fast, and robust async S3/HTTP downloader.
"""

from .download import (
    download,
    download_async,
    configure,
    Downloader,
    DownloadConfig,
    DownloadResult,
)
from .patcher import patch_huggingface_hub, unpatch_huggingface_hub, is_patched
from .progress import (
    ProgressTracker,
    TqdmProgressTracker,
    NoopProgressTracker,
    CallbackProgressTracker,
)

__version__ = "0.0.1"

__all__ = [
    # Download API
    "download",
    "download_async",
    "configure",
    "Downloader",
    "DownloadConfig",
    "DownloadResult",
    # Patcher
    "patch_huggingface_hub",
    "unpatch_huggingface_hub",
    "is_patched",
    # Progress
    "ProgressTracker",
    "TqdmProgressTracker",
    "NoopProgressTracker",
    "CallbackProgressTracker",
]
