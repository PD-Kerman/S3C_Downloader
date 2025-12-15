# S3impleClient Architecture

## Module Structure

```
s3impleclient/
├── __init__.py          # Public API exports
├── cli.py               # Command-line interface
├── patcher.py           # HuggingFace Hub patcher (download + upload)
├── progress.py          # Progress tracking (shared by download/upload)
├── download/
│   ├── __init__.py      # Download submodule exports
│   ├── api.py           # High-level sync/async API
│   ├── config.py        # Configuration dataclass
│   ├── core.py          # Core Downloader class
│   └── result.py        # Result dataclasses
└── upload/
    ├── __init__.py      # Upload submodule exports
    ├── api.py           # High-level sync/async API
    ├── config.py        # Configuration dataclass
    ├── core.py          # Core Uploader class
    └── result.py        # Result dataclasses
```

## Component Overview

### 1. Download Module (`download/`)

#### `config.py`
```python
@dataclass
class DownloadConfig:
    chunk_size: int = 4 * 1024 * 1024      # 4MB per HTTP range request
    write_chunk_size: int = 128 * 1024 * 1024  # 128MB per disk write
    max_workers: int = 8                    # Parallel HTTP requests
    timeout: float = 30.0
    max_retries: int = 5
    buffer_size: int = 64 * 1024           # 64KB
    follow_redirects: bool = True
    headers: dict[str, str] = field(default_factory=dict)
```

#### `core.py` - Downloader Class

Main methods:
- `probe_url()`: HEAD request to detect capabilities
- `calculate_shards()`: Compute byte ranges for parallel download
- `download_shard()`: Download single range with retry
- `download_parallel()`: Orchestrate parallel shard downloads
- `download_single_stream()`: Fallback sequential download
- `download_to_file_async()`: High-level file download
- `download_to_fileobj_async()`: Low-level fileobj download (used by patcher)

#### `api.py` - Public API

- `download()`: Sync download function
- `download_async()`: Async download function
- `configure()`: Set default configuration
- `run_async()`: Event loop management utility

### 2. Upload Module (`upload/`)

#### `config.py`
```python
@dataclass
class UploadConfig:
    max_workers_per_file: int = 8   # Parallel parts per file
    max_file_concurrency: int = 4   # Parallel files (multi-file upload)
    prefetch_factor: int = 4        # Read 8*4=32 parts at once
    timeout: float = 60.0
    max_retries: int = 5
    buffer_size: int = 64 * 1024    # 64KB
    headers: dict[str, str] = field(default_factory=dict)
```

#### `core.py` - Uploader Class

Main methods:
- `upload_single_part()`: Upload entire file as single PUT
- `upload_part()`: Upload single multipart part with retry
- `upload_large_chunk()`: Upload multiple parts in parallel (semaphore-limited)
- `upload_multipart_pipelined()`: Pipeline read/upload for large files
- `upload_file_async()`: High-level file upload
- `upload_files_async()`: Multi-file concurrent upload
- `upload_fileobj_async()`: Upload from file object (for patcher)

#### `api.py` - Public API

- `upload()`: Sync upload single file
- `upload_async()`: Async upload single file
- `upload_files()`: Sync upload multiple files
- `upload_files_async()`: Async upload multiple files
- `configure()`: Set default configuration
- `run_async()`: Event loop management utility

### 3. Progress Module (`progress.py`)

Abstract base and implementations:
- `ProgressTracker`: ABC defining interface
- `NoopProgressTracker`: Silent (no progress)
- `TqdmProgressTracker`: tqdm-based with `[S3C]` prefix
- `CallbackProgressTracker`: Custom callback function
- `CompositeProgressTracker`: Combine multiple trackers

### 4. Patcher Module (`patcher.py`)

Download patching:
- `patch_huggingface_hub()`: Replace `http_get` with parallel version
- `unpatch_huggingface_hub()`: Restore original
- `is_patched()`: Check patch status

Upload patching:
- `patch_huggingface_hub_upload()`: Replace `_upload_lfs_files` with parallel version
- `unpatch_huggingface_hub_upload()`: Restore original
- `is_upload_patched()`: Check patch status

Combined:
- `patch_all()`: Patch both download and upload
- `unpatch_all()`: Restore both

Logging:
- `configure_logging()`: Set logging level for all S3impleClient loggers

### 5. CLI Module (`cli.py`)

Commands:
- `s3c download <url> [dest]`: Download file with progress
- `s3c upload <file> --url|--part-urls`: Upload file

## Data Flow

### Standard Download

```
User calls download()
        │
        ▼
    run_async()
        │
        ▼
    download_async()
        │
        ▼
    Downloader.download_to_file_async()
        │
        ├── probe_url() ──────────────────┐
        │       HEAD request              │
        │       ◄─ final_url, size, range_support
        │                                 │
        ├── supports_range AND size > chunk_size?
        │       │                         │
        │       ├── YES: download_parallel()
        │       │         │
        │       │         ├── calculate_shards()
        │       │         │
        │       │         └── asyncio.gather(
        │       │               download_shard() × N
        │       │             )
        │       │
        │       └── NO: download_single_stream()
        │
        └── Return DownloadResult
```

### Standard Upload

```
User calls upload()
        │
        ▼
    run_async()
        │
        ▼
    upload_async()
        │
        ▼
    Uploader.upload_file_async()
        │
        ├── Single part? (upload_url only)
        │       │
        │       └── upload_single_part()
        │
        └── Multipart? (part_urls + chunk_size)
                │
                └── upload_multipart_pipelined()
                        │
                        ├── Read large chunk (prefetch × workers × part_size)
                        │
                        ├── Pipeline loop:
                        │       │
                        │       ├── upload_large_chunk() (parallel with semaphore)
                        │       │
                        │       └── Read next chunk (concurrent)
                        │
                        └── Send completion request
```

### HuggingFace Download Patch Flow

```
User calls hf_hub_download()
        │
        ▼
    [HF internal logic]
        │
        ▼
    http_get()  ◄── PATCHED
        │
        ▼
    patched_http_get()
        │
        ├── Create progress tracker
        │
        └── run_async(
              downloader.download_to_fileobj_async()
            )
```

### HuggingFace Upload Patch Flow

```
User calls upload_folder() / upload_file()
        │
        ▼
    create_commit()
        │
        ▼
    LFS batch endpoint ──► part URLs
        │
        ▼
    _upload_lfs_files()  ◄── PATCHED
        │
        ▼
    patched_upload_lfs_files()
        │
        ├── Filter already-uploaded files
        │
        ├── For each file (concurrent up to max_file_concurrency):
        │       │
        │       ├── Extract part URLs from batch response
        │       │
        │       ├── upload_multipart_pipelined()
        │       │       │
        │       │       └── Parallel parts with semaphore
        │       │
        │       ├── Send completion request
        │       │
        │       └── Verify upload
        │
        └── Return (void - errors raised)
```

## Event Loop Management

The `run_async()` function handles three scenarios:

1. **No running loop**: Use `asyncio.run()`
2. **Running loop + nest_asyncio**: Apply and use `loop.run_until_complete()`
3. **Running loop, no nest_asyncio**: Execute in separate thread

```python
def run_async(coro):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop is None:
        return asyncio.run(coro)
    else:
        # Try nest_asyncio, fallback to thread
        ...
```

## Concurrency Model

### Download: Parallel Shard Download

```python
async def download_parallel(...):
    file_lock = asyncio.Lock()

    # Pre-allocate file
    output_file.seek(total_size - 1)
    output_file.write(b"\0")

    # Download all shards concurrently
    tasks = [download_shard(...) for shard in shards]
    await asyncio.gather(*tasks)
```

### Upload: Semaphore-Limited Parallel Parts

```python
async def upload_large_chunk(part_urls, part_data, ...):
    semaphore = asyncio.Semaphore(max_workers_per_file)

    async def upload_with_semaphore(idx):
        async with semaphore:
            return await upload_part(part_urls[idx], part_data[idx])

    # All start immediately, semaphore limits concurrent
    tasks = [upload_with_semaphore(i) for i in range(len(part_data))]
    return await asyncio.gather(*tasks)
```

### Multi-File Upload: File-Level Semaphore

```python
async def upload_files_async(files, ...):
    file_semaphore = asyncio.Semaphore(max_file_concurrency)

    async def upload_one(file_info):
        async with file_semaphore:
            return await upload_file_async(file_info)

    tasks = [upload_one(f) for f in files]
    return await asyncio.gather(*tasks)
```

## Error Handling

### Retry Logic

```python
for attempt in range(max_retries + 1):
    try:
        # Download/upload operation
        return
    except (httpx.HTTPError, httpx.StreamError):
        if attempt < max_retries:
            wait_time = min(2 ** attempt, 30)  # Exponential backoff
            await asyncio.sleep(wait_time)
        continue
raise last_error
```

### Result Pattern

```python
@dataclass
class DownloadResult:
    success: bool
    path: Path | None
    total_bytes: int
    error: Exception | None = None

@dataclass
class UploadResult:
    success: bool
    path: Path | None
    total_bytes: int
    parts: list[PartResult] = field(default_factory=list)
    error: Exception | None = None
```

Operations return result objects instead of raising, allowing callers to handle errors gracefully.

## Logging

S3impleClient uses Python's standard logging module:

```python
import logging

# Configure all S3impleClient loggers
s3c.configure_logging(logging.INFO)   # See config details
s3c.configure_logging(logging.DEBUG)  # See per-chunk progress
```

Loggers:
- `s3impleclient.download.core`
- `s3impleclient.upload.core`
- `s3impleclient.patcher`

Log format: `[S3C] LEVEL - message`
