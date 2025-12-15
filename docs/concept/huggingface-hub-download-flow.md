# HuggingFace Hub Download Flow

## Overview

This document describes how `huggingface_hub` downloads files and where S3impleClient integrates.

## Download Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                     hf_hub_download()                            │
│  - Resolves repo_id, filename, revision                         │
│  - Checks local cache                                            │
│  - Builds HF URL: huggingface.co/{repo}/resolve/{rev}/{file}    │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                   get_hf_file_metadata()                         │
│  - HEAD request to HF URL                                        │
│  - Follows relative redirects (renamed repos)                    │
│  - Returns: commit_hash, etag, location, size                    │
│                                                                  │
│  location = CDN URL (presigned S3 for LFS files)                │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                _download_to_tmp_and_move()                       │
│  - Creates incomplete file path                                  │
│  - Checks disk space                                             │
│  - Calls http_get() or xet_get()                                │
│  - Moves completed file to final location                        │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                       http_get()  ◄── S3impleClient patches here│
│                                                                  │
│  Original behavior:                                              │
│  - Single-stream download with httpx                             │
│  - Streaming chunks to temp_file                                 │
│  - Progress via tqdm                                             │
│  - Retry on connection errors                                    │
│                                                                  │
│  Patched behavior:                                               │
│  - Probe URL for range support                                   │
│  - Parallel range requests if supported                          │
│  - Same API, faster download                                     │
└─────────────────────────────────────────────────────────────────┘
```

## http_get Function Signature

```python
def http_get(
    url: str,                              # CDN/S3 URL (after redirect)
    temp_file: BinaryIO,                   # File object to write to
    *,
    resume_size: int = 0,                  # Bytes already downloaded
    headers: dict[str, Any] | None = None, # HTTP headers (auth removed for CDN)
    expected_size: int | None = None,      # For validation
    displayed_filename: str | None = None, # Progress bar description
    tqdm_class: type | None = None,        # Custom tqdm class
    _nb_retries: int = 5,                  # Internal retry counter
    _tqdm_bar: Any | None = None,          # External progress bar
) -> None:
```

## Key Observations

### URL Flow

1. **Initial URL**: `https://huggingface.co/{repo}/resolve/{rev}/{file}`
2. **After HEAD**: Redirects to CDN URL (e.g., CloudFront)
3. **CDN URL**: Presigned S3 URL with auth in query params

### Header Handling

- `authorization` header removed when downloading from CDN
- CDN auth is in the presigned URL itself
- Custom headers passed through

### Progress Tracking

- Uses tqdm or custom progress class
- External `_tqdm_bar` can be passed for nested progress
- `displayed_filename` truncated to 40 chars

### Resume Support

- Uses `Range` header for resume
- Recursive retry on connection errors
- Resume position tracked in `resume_size`

## Patching Strategy

Our patch maintains full API compatibility:

```python
def patched_http_get(url, temp_file, *, resume_size=0, ...):
    # 1. Same signature as original
    # 2. Probe URL for range support
    # 3. If supported and file large enough: parallel download
    # 4. Otherwise: fall back to single stream
    # 5. Same error handling and validation
```

### Why Patch http_get?

1. **Minimal invasion**: Single function replacement
2. **Full compatibility**: Same API contract
3. **Transparent**: Existing code works unchanged
4. **Reversible**: Can unpatch anytime

### Alternative Approaches Considered

1. **Patch hf_hub_download**: Too high-level, loses cache logic
2. **Patch httpx**: Too low-level, affects all HTTP
3. **Custom download function**: Requires code changes
4. **Environment variable**: HF doesn't support custom downloaders

## Integration Example

```python
import s3impleclient as s3c
from huggingface_hub import hf_hub_download

# Apply patch
s3c.patch_huggingface_hub()

# Use HF normally - now uses parallel downloads
path = hf_hub_download("gpt2", "model.safetensors")

# Restore original
s3c.unpatch_huggingface_hub()
```

## Limitations

1. **Resume + Parallel**: Currently falls back to single-stream for resume
2. **XET files**: Not patched (uses separate xet_get function)
3. **Very small files**: No benefit from parallelization
