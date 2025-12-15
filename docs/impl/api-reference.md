# API Reference

## Download API

### `download(url, dest, **kwargs) -> DownloadResult`

Synchronous download function.

**Parameters:**
- `url` (str): URL to download
- `dest` (Path | str): Destination file path
- `headers` (dict[str, str] | None): Additional HTTP headers
- `expected_size` (int | None): Expected file size for validation
- `show_progress` (bool): Show progress bar (default: True)
- `progress_desc` (str | None): Progress bar description

**Returns:** `DownloadResult`

**Example:**
```python
import s3impleclient as s3c

result = s3c.download(
    url="https://example.com/file.bin",
    dest="./downloads/file.bin",
    show_progress=True,
)

if result.success:
    print(f"Downloaded {result.total_bytes} bytes to {result.path}")
else:
    print(f"Failed: {result.error}")
```

---

### `download_async(url, dest, **kwargs) -> DownloadResult`

Asynchronous download function.

**Parameters:** Same as `download()`

**Example:**
```python
import asyncio
import s3impleclient as s3c

async def main():
    result = await s3c.download_async(
        url="https://example.com/file.bin",
        dest="./downloads/file.bin",
    )
    print(f"Success: {result.success}")

asyncio.run(main())
```

---

### `configure_download(config: DownloadConfig) -> None`

Configure the default downloader.

**Example:**
```python
import s3impleclient as s3c

s3c.configure_download(s3c.DownloadConfig(
    max_workers=16,
    chunk_size=4 * 1024 * 1024,  # 4MB per HTTP request
    write_chunk_size=128 * 1024 * 1024,  # 128MB per disk write
    timeout=60.0,
))
```

---

## Upload API

### `upload(file_path, **kwargs) -> UploadResult`

Synchronous upload function.

**Parameters:**
- `file_path` (Path | str): Path to file to upload
- `upload_url` (str | None): URL for single-part upload
- `part_urls` (list[str] | None): List of pre-signed URLs for multipart
- `chunk_size` (int | None): Size of each part (required for multipart)
- `completion_url` (str | None): URL to POST completion (optional)
- `headers` (dict[str, str] | None): Additional HTTP headers
- `show_progress` (bool): Show progress bar (default: True)
- `progress_desc` (str | None): Progress bar description

**Returns:** `UploadResult`

**Example:**
```python
import s3impleclient as s3c

# Single-part upload
result = s3c.upload(
    file_path="./data.bin",
    upload_url="https://s3.../presigned-put-url",
)

# Multipart upload
result = s3c.upload(
    file_path="./large-file.bin",
    part_urls=["https://s3.../part1", "https://s3.../part2", ...],
    chunk_size=64 * 1024 * 1024,  # 64MB (from server)
    completion_url="https://s3.../complete",
)

if result.success:
    print(f"Uploaded {result.total_bytes} bytes in {len(result.parts)} parts")
```

---

### `upload_async(file_path, **kwargs) -> UploadResult`

Asynchronous upload function.

**Parameters:** Same as `upload()`

**Example:**
```python
import asyncio
import s3impleclient as s3c

async def main():
    result = await s3c.upload_async(
        file_path="./large-file.bin",
        part_urls=part_urls,
        chunk_size=64 * 1024 * 1024,
    )
    print(f"Success: {result.success}")

asyncio.run(main())
```

---

### `upload_files(files, **kwargs) -> MultiFileUploadResult`

Upload multiple files concurrently (sync).

**Parameters:**
- `files` (list[dict]): List of file upload specs
- `headers` (dict[str, str] | None): Additional headers for all uploads
- `show_progress` (bool): Show progress bar

**File spec dict keys:**
- `file_path`: Path to file (required)
- `upload_url`: URL for single-part (optional)
- `part_urls`: List of URLs for multipart (optional)
- `chunk_size`: Part size for multipart (optional)
- `completion_url`: Completion URL (optional)

**Returns:** `MultiFileUploadResult`

**Example:**
```python
result = s3c.upload_files([
    {"file_path": "./file1.bin", "upload_url": "https://..."},
    {"file_path": "./file2.bin", "part_urls": [...], "chunk_size": 64*1024*1024},
])

print(f"Uploaded {len(result.results)} files, {len(result.failed)} failed")
```

---

### `upload_files_async(files, **kwargs) -> MultiFileUploadResult`

Upload multiple files concurrently (async).

**Parameters:** Same as `upload_files()`

---

### `configure_upload(config: UploadConfig) -> None`

Configure the default uploader.

**Example:**
```python
import s3impleclient as s3c

s3c.configure_upload(s3c.UploadConfig(
    max_workers_per_file=16,   # Parallel parts per file
    max_file_concurrency=4,    # Parallel files
    prefetch_factor=4,         # Read 64 parts ahead
    timeout=120.0,
))
```

---

## Data Classes

### `DownloadConfig`

```python
@dataclass
class DownloadConfig:
    chunk_size: int = 4 * 1024 * 1024       # 4MB per HTTP request
    write_chunk_size: int = 128 * 1024 * 1024  # 128MB per disk write
    max_workers: int = 8                     # Max parallel connections
    timeout: float = 30.0                    # Connection timeout
    max_retries: int = 5                     # Retry attempts per shard
    buffer_size: int = 64 * 1024             # Read buffer size
    follow_redirects: bool = True            # Follow HTTP redirects
    headers: dict[str, str]                  # Default headers
```

### `DownloadResult`

```python
@dataclass
class DownloadResult:
    success: bool              # Whether download succeeded
    path: Path | None          # Path to downloaded file
    total_bytes: int           # Total bytes downloaded
    error: Exception | None    # Exception if failed
```

### `UploadConfig`

```python
@dataclass
class UploadConfig:
    max_workers_per_file: int = 8   # Parallel parts per file
    max_file_concurrency: int = 4   # Parallel files (multi-file)
    prefetch_factor: int = 4        # Read workers*prefetch parts ahead
    timeout: float = 60.0           # Per-part timeout
    max_retries: int = 5            # Retry attempts per part
    buffer_size: int = 64 * 1024    # Read buffer size
    headers: dict[str, str]         # Default headers
```

### `UploadResult`

```python
@dataclass
class UploadResult:
    success: bool                   # Whether upload succeeded
    path: Path | None               # Path to uploaded file
    total_bytes: int                # Total bytes uploaded
    parts: list[PartResult]         # Part results (for multipart)
    error: Exception | None         # Exception if failed
```

### `PartResult`

```python
@dataclass
class PartResult:
    part_number: int    # 1-indexed part number
    etag: str           # ETag from server
    size: int           # Bytes in this part
```

### `MultiFileUploadResult`

```python
@dataclass
class MultiFileUploadResult:
    success: bool                              # True if all succeeded
    results: list[UploadResult]                # Successful uploads
    failed: list[tuple[Path | str, Exception]] # Failed uploads
```

---

## Patcher API

### Download Patching

#### `patch_huggingface_hub(config=None) -> bool`

Patch `huggingface_hub.file_download.http_get` to use S3impleClient.

**Parameters:**
- `config` (DownloadConfig | None): Optional configuration

**Returns:** True if patched successfully, False if already patched or module not found

#### `unpatch_huggingface_hub() -> bool`

Restore original `http_get` function.

**Returns:** True if unpatched successfully, False if not patched

#### `is_patched() -> bool`

Check if HuggingFace Hub download is currently patched.

---

### Upload Patching

#### `patch_huggingface_hub_upload(config=None) -> bool`

Patch `huggingface_hub._commit_api._upload_lfs_files` to use S3impleClient.

**Parameters:**
- `config` (UploadConfig | None): Optional configuration

**Returns:** True if patched successfully, False if already patched or module not found

#### `unpatch_huggingface_hub_upload() -> bool`

Restore original `_upload_lfs_files` function.

**Returns:** True if unpatched successfully, False if not patched

#### `is_upload_patched() -> bool`

Check if HuggingFace Hub upload is currently patched.

---

### Combined Patching

#### `patch_all(download_config=None, upload_config=None) -> tuple[bool, bool]`

Patch both download and upload in huggingface_hub.

**Parameters:**
- `download_config` (DownloadConfig | None): Download configuration
- `upload_config` (UploadConfig | None): Upload configuration

**Returns:** Tuple of (download_patched, upload_patched)

#### `unpatch_all() -> tuple[bool, bool]`

Restore both download and upload in huggingface_hub.

**Returns:** Tuple of (download_unpatched, upload_unpatched)

---

### Example: Patching HuggingFace Hub

```python
import s3impleclient as s3c
from huggingface_hub import hf_hub_download, upload_folder

# Patch downloads
s3c.patch_huggingface_hub()

# Now uses parallel downloads
path = hf_hub_download("gpt2", "config.json")

# Patch uploads with custom config
s3c.patch_huggingface_hub_upload(s3c.UploadConfig(
    max_workers_per_file=16,
    prefetch_factor=4,
))

# Now uses parallel multipart uploads
upload_folder(folder_path="./model", repo_id="user/model")

# Restore original behavior
s3c.unpatch_all()
```

---

## Logging API

### `configure_logging(level=logging.WARNING) -> None`

Configure S3impleClient logging.

**Parameters:**
- `level` (int): Logging level (default: WARNING)

**Example:**
```python
import logging
import s3impleclient as s3c

# See upload/download configuration
s3c.configure_logging(logging.INFO)

# See per-chunk progress details
s3c.configure_logging(logging.DEBUG)
```

**Log output format:** `[S3C] LEVEL - message`

---

## Progress Tracking

### `ProgressTracker` (ABC)

Abstract base class for progress tracking.

```python
class ProgressTracker(ABC):
    def set_total(self, total: int) -> None: ...
    def update(self, n: int) -> None: ...
    def close(self) -> None: ...
```

### `TqdmProgressTracker`

tqdm-based progress bar with `[S3C]` prefix.

```python
tracker = TqdmProgressTracker(
    desc="Downloading",      # Description
    total=1000000,           # Total bytes
    initial=0,               # Initial progress
    show_prefix=True,        # Show [S3C] prefix
    tqdm_class=None,         # Custom tqdm class
)
```

### `CallbackProgressTracker`

Custom callback-based tracker.

```python
def my_callback(current: int, total: int):
    print(f"{current}/{total}")

tracker = CallbackProgressTracker(my_callback)
```

### `NoopProgressTracker`

Silent tracker (no output).

### `CompositeProgressTracker`

Combine multiple trackers.

```python
tracker = CompositeProgressTracker(
    TqdmProgressTracker(desc="Visual"),
    CallbackProgressTracker(log_progress),
)
```

---

## Downloader Class

### `Downloader(config=None)`

Low-level downloader with full control.

```python
from s3impleclient import Downloader, DownloadConfig

downloader = Downloader(DownloadConfig(max_workers=16))

# Async download to file
result = await downloader.download_to_file_async(
    url="https://example.com/file.bin",
    dest="./file.bin",
)

# Async download to file object
with open("./file.bin", "wb") as f:
    bytes_downloaded = await downloader.download_to_fileobj_async(
        url="https://example.com/file.bin",
        fileobj=f,
    )
```

---

## Uploader Class

### `Uploader(config=None)`

Low-level uploader with full control.

```python
from s3impleclient import Uploader, UploadConfig

uploader = Uploader(UploadConfig(max_workers_per_file=16))

# Async upload file
result = await uploader.upload_file_async(
    file_path="./large-file.bin",
    part_urls=part_urls,
    chunk_size=64 * 1024 * 1024,
)

# Async upload multiple files
result = await uploader.upload_files_async(
    files=[
        {"file_path": "./file1.bin", "part_urls": [...], "chunk_size": 64*1024*1024},
        {"file_path": "./file2.bin", "upload_url": "https://..."},
    ]
)
```

---

## CLI

### Download

```bash
# Basic download
s3c download https://example.com/file.bin

# With output path
s3c download https://example.com/file.bin -o ./myfile.bin

# Custom workers and chunk size
s3c download https://example.com/file.bin -w 16 -c 20

# With custom header
s3c download https://example.com/file.bin -H "Authorization: Bearer token"

# Quiet mode (no progress bar)
s3c download https://example.com/file.bin -q
```

### Upload

```bash
# Single-part upload
s3c upload ./file.bin --url https://s3.../presigned-url

# Multipart upload (URLs in JSON file)
s3c upload ./large-file.bin --part-urls parts.json --chunk-size 67108864

# With custom workers
s3c upload ./large-file.bin --part-urls parts.json --chunk-size 67108864 -w 16
```
