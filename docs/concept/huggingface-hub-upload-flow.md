# HuggingFace Hub Upload Flow

## Overview

This document describes how `huggingface_hub` uploads files to the Hub and where S3impleClient integrates for faster parallel uploads.

## Upload Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                     upload_folder() / upload_file()             │
│  - Scans folder for files                                       │
│  - Computes SHA256 for each file (LFS detection)                │
│  - Creates CommitOperationAdd for each file                     │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     create_commit()                              │
│  - Groups operations by type (add, delete, copy)                │
│  - Identifies LFS files (based on size/extension)               │
│  - Calls LFS batch endpoint to get upload URLs                  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     LFS Batch Request                            │
│                                                                  │
│  POST /api/{repo_type}s/{repo_id}/info/lfs/objects/batch        │
│                                                                  │
│  Request:                                                        │
│  {                                                               │
│    "operation": "upload",                                        │
│    "objects": [{"oid": "sha256...", "size": 1234567890}]        │
│  }                                                               │
│                                                                  │
│  Response (per object):                                          │
│  {                                                               │
│    "oid": "sha256...",                                          │
│    "actions": {                                                  │
│      "upload": {                                                 │
│        "href": "https://s3.amazonaws.com/...",                  │
│        "header": {                                               │
│          "chunk_size": "67108864",  # 64MB                      │
│          "1": "https://s3.../part1?...",                        │
│          "2": "https://s3.../part2?...",                        │
│          ...                                                     │
│        }                                                         │
│      },                                                          │
│      "verify": {"href": "https://huggingface.co/.../verify"}    │
│    }                                                             │
│  }                                                               │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              _upload_lfs_files()  ◄── S3impleClient patches here│
│                                                                  │
│  Original behavior:                                              │
│  - Thread pool (num_threads=5)                                   │
│  - Sequential part uploads within each file                      │
│  - Limited parallelism                                           │
│                                                                  │
│  Patched behavior:                                               │
│  - Async with configurable concurrency                           │
│  - Parallel parts within file (semaphore-limited)                │
│  - Pipelined disk reads                                          │
│  - Much faster for large files                                   │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     Part Upload + Completion                     │
│                                                                  │
│  For each part:                                                  │
│    PUT https://s3.../partN?signed_params                        │
│    Response: ETag header                                         │
│                                                                  │
│  After all parts:                                                │
│    POST https://s3.../upload?signed_params                      │
│    Body: {"oid": "...", "parts": [{"partNumber": 1, "etag": ...}]}
│                                                                  │
│  Verification:                                                   │
│    POST https://huggingface.co/.../verify                       │
│    Body: {"oid": "...", "size": ...}                            │
└─────────────────────────────────────────────────────────────────┘
```

## _upload_lfs_files Function

### Original Signature

```python
def _upload_lfs_files(
    *,
    actions: list[dict[str, Any]],      # LFS batch response actions
    oid2addop: dict[str, CommitOperationAdd],  # SHA256 -> operation mapping
    headers: dict[str, str],             # Auth headers
    endpoint: str | None = None,         # HF endpoint override
    num_threads: int = 5,                # Thread pool size (ignored by us)
) -> None:
```

### Key Data Structures

**CommitOperationAdd:**
```python
class CommitOperationAdd:
    path_in_repo: str           # "model.safetensors"
    path_or_fileobj: str | BinaryIO  # Local path or file object
    upload_info: UploadInfo     # Contains size, sha256
```

**LFS Batch Action:**
```python
{
    "oid": "abc123...",  # SHA256 of file
    "actions": {
        "upload": {
            "href": "https://s3.../base-url",
            "header": {
                "chunk_size": "67108864",
                "1": "https://s3.../part1",
                "2": "https://s3.../part2",
                # ... more part URLs
            }
        },
        "verify": {
            "href": "https://huggingface.co/.../verify"
        }
    }
}
```

### Skip Logic

If `actions` is None in the batch response, the file already exists:
```python
if action.get("actions") is None:
    # File already present upstream, skip
    return
```

## Patching Strategy

Our patch replaces `_upload_lfs_files` with an async version:

```python
def patched_upload_lfs_files(
    *, actions, oid2addop, headers, endpoint=None, num_threads=5
):
    # 1. Filter out already-present files
    # 2. For each remaining file:
    #    - Extract part URLs from header
    #    - Upload parts in parallel (semaphore-limited)
    #    - Send completion request
    #    - Verify upload
    # 3. All files upload concurrently (up to max_file_concurrency)
```

### Why Patch _upload_lfs_files?

1. **Right abstraction level**: Handles LFS protocol details
2. **Batch access**: Can optimize across multiple files
3. **Full control**: Can parallelize both files and parts
4. **Minimal risk**: Isolated from caching/commit logic

### Alternative Approaches Considered

1. **Patch upload_folder**: Too high-level, loses control over individual files
2. **Patch create_commit**: Would need to duplicate commit logic
3. **Patch httpx**: Too low-level, can't optimize for multipart
4. **Custom upload function**: Requires user code changes

## Part URL Extraction

Part URLs are encoded in the upload action header:

```python
def _get_sorted_parts_urls(header: dict, file_size: int, chunk_size: int):
    # Header contains: {"chunk_size": "64MB", "1": "url1", "2": "url2", ...}
    sorted_urls = [
        url for _, url in sorted([
            (int(num), url) for num, url in header.items()
            if num.isdigit()
        ], key=lambda t: t[0])
    ]
    # Validate part count matches expected
    expected = ceil(file_size / chunk_size)
    assert len(sorted_urls) == expected
    return sorted_urls
```

## Integration Example

```python
import logging
import s3impleclient as s3c
from huggingface_hub import upload_folder

# Enable logging to see upload details
s3c.configure_logging(logging.INFO)

# Patch with custom config
s3c.patch_huggingface_hub_upload(s3c.UploadConfig(
    max_workers_per_file=16,   # 16 concurrent parts per file
    max_file_concurrency=4,    # 4 files uploading at once
    prefetch_factor=4,         # Read 64 parts ahead (4GB)
))

# Upload normally - now uses parallel multipart
upload_folder(
    folder_path="./my-model",
    repo_id="username/my-model",
)

# Restore original behavior
s3c.unpatch_huggingface_hub_upload()
```

## Logging Output

With `logging.INFO`:
```
[S3C] INFO - Patching HF upload: max_workers_per_file=16, max_file_concurrency=4, prefetch_factor=4
[S3C] INFO - Upload config: file_size=2048.0MB, num_parts=32, part_size=64.0MB, parts_per_chunk=64, large_chunk_size=4096.0MB, max_workers=16
[S3C] INFO - Upload complete: 32 parts uploaded
```

With `logging.DEBUG`:
```
[S3C] DEBUG - Read first chunk: 32 parts
[S3C] DEBUG - Uploading parts 1-32 while reading next chunk
[S3C] DEBUG - Uploading final parts 33-48
```

## Limitations

1. **File Path Required**: Multipart upload needs actual file path (not file object) for pipelining
2. **Part Size Fixed**: Server determines 64MB part size
3. **No Resume**: Failed uploads must restart (HF doesn't expose upload ID)
4. **XET Files**: Not patched (uses separate upload mechanism)

## Performance Comparison

Typical improvements for large model uploads:

| File Size | Original (5 threads) | S3impleClient (16 workers) |
|-----------|---------------------|---------------------------|
| 2GB       | ~3-4 minutes        | ~45-60 seconds           |
| 10GB      | ~15-20 minutes      | ~4-5 minutes             |
| 50GB      | ~1+ hours           | ~20-25 minutes           |

Actual results depend on network bandwidth and server performance.
