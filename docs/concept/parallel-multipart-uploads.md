# Parallel Multipart Uploads

## Overview

S3 and similar object storage systems support multipart uploads, where large files are split into parts that can be uploaded independently. This enables parallel uploading for faster transfers and resilience (failed parts can be retried without re-uploading the entire file).

## How It Works

### 1. Multipart Upload Protocol

The standard S3 multipart upload flow:

1. **Initiate**: Server returns upload ID and pre-signed URLs for each part
2. **Upload Parts**: Upload each part to its pre-signed URL, receive ETag
3. **Complete**: POST all part numbers + ETags to finalize

```
Client                              Server
   │                                   │
   │──── Initiate Multipart ──────────►│
   │◄─── Upload ID + Part URLs ────────│
   │                                   │
   │──── PUT /part1 ──────────────────►│
   │◄─── ETag: "abc123" ──────────────│
   │──── PUT /part2 ──────────────────►│
   │◄─── ETag: "def456" ──────────────│
   │      ...                          │
   │                                   │
   │──── Complete (parts + ETags) ────►│
   │◄─── Success ─────────────────────│
```

### 2. Parallel Upload Strategy

S3impleClient uploads multiple parts concurrently, limited by a semaphore:

```
┌─────────────────────────────────────────────────────────────┐
│                     8 Worker Threads                         │
├─────────────────────────────────────────────────────────────┤
│ Part 1  ─►│ Part 9  ─►│ Part 17 ─►│ ...                     │
│ Part 2  ─►│ Part 10 ─►│ Part 18 ─►│                         │
│ Part 3  ─►│ Part 11 ─►│ Part 19 ─►│                         │
│ Part 4  ─►│ Part 12 ─►│ Part 20 ─►│                         │
│ Part 5  ─►│ Part 13 ─►│ Part 21 ─►│                         │
│ Part 6  ─►│ Part 14 ─►│ Part 22 ─►│                         │
│ Part 7  ─►│ Part 15 ─►│ Part 23 ─►│                         │
│ Part 8  ─►│ Part 16 ─►│ Part 24 ─►│                         │
│     │          │          │                                 │
│     └──────────┴──────────┴── 8 concurrent at any time     │
└─────────────────────────────────────────────────────────────┘
```

### 3. Pipelined I/O with Large Chunks

To avoid memory bloat while maintaining parallelism, we use "large chunks":

**Large Chunk Size** = `max_workers_per_file × prefetch_factor × part_size`

Example with defaults (8 workers, 4 prefetch, 64MB parts):
- Large chunk = 8 × 4 × 64MB = 2GB
- Read 2GB into memory (32 parts)
- Upload 8 parts at a time (semaphore-limited)
- While uploading, read next 2GB

```
Time ─────────────────────────────────────────────────────────►

┌─────────────────────────────────────────────────────────────┐
│ Read Large Chunk 0 (32 parts, 2GB)                          │
│                          │ Upload Parts 0-7   (parallel)    │
│                          │ Upload Parts 8-15  (parallel)    │
│                          │ Upload Parts 16-23 (parallel)    │
│                          │ Upload Parts 24-31 │ Read Chunk 1│
│                                               │ Upload...   │
└─────────────────────────────────────────────────────────────┘
```

### 4. Within Large Chunk: Parallel Upload

All parts within a large chunk are uploaded using `asyncio.gather` with semaphore:

```python
semaphore = asyncio.Semaphore(max_workers_per_file)

async def upload_with_semaphore(part_data, part_url):
    async with semaphore:  # At most 8 concurrent
        return await upload_part(part_data, part_url)

# All 32 parts start immediately, but semaphore limits to 8 at a time
tasks = [upload_with_semaphore(d, u) for d, u in zip(parts_data, urls)]
results = await asyncio.gather(*tasks)
```

## Why Parallel Uploads Are Faster

### 1. TCP Connection Utilization

Multiple concurrent connections can:
- Saturate upload bandwidth
- Work around per-connection throttling
- Reduce impact of connection latency

### 2. Pipelining Disk I/O

Without pipelining:
```
Read → Upload → Read → Upload → Read → Upload
──────────────────────────────────────────────► Time
```

With pipelining:
```
Read 0 → Read 1 → Read 2 → ...
    Upload 0 → Upload 1 → Upload 2 → ...
───────────────────────────────────────────► Time (faster!)
```

### 3. Resilience

- Failed parts retry independently
- No need to re-read or re-upload successful parts
- Exponential backoff prevents thundering herd

## Configuration

### `UploadConfig` Parameters

```python
@dataclass
class UploadConfig:
    max_workers_per_file: int = 8   # Parallel uploads per file
    max_file_concurrency: int = 4   # Parallel files (multi-file upload)
    prefetch_factor: int = 4        # Read ahead multiplier
    timeout: float = 60.0           # Per-part timeout
    max_retries: int = 5            # Retry attempts per part
```

### Memory Usage

Large chunk size determines peak memory:

| Workers | Prefetch | Part Size | Memory per File |
|---------|----------|-----------|-----------------|
| 8       | 4        | 64MB      | 2GB             |
| 8       | 2        | 64MB      | 1GB             |
| 4       | 4        | 64MB      | 1GB             |
| 16      | 4        | 64MB      | 4GB             |

### Tuning Recommendations

**High bandwidth, lots of RAM:**
```python
UploadConfig(
    max_workers_per_file=16,
    prefetch_factor=4,  # 4GB memory per file
)
```

**Limited memory:**
```python
UploadConfig(
    max_workers_per_file=8,
    prefetch_factor=2,  # 1GB memory per file
)
```

**Many small files:**
```python
UploadConfig(
    max_workers_per_file=4,
    max_file_concurrency=8,  # More files in parallel
    prefetch_factor=2,
)
```

## S3 and CDN Considerations

### AWS S3

- Parts must be 5MB-5GB (except last part)
- Up to 10,000 parts per upload
- Pre-signed URLs work for parallel uploads
- ETag is MD5 hash of part content

### HuggingFace Hub

- Uses 64MB part size by default
- Pre-signed URLs from LFS batch endpoint
- Completion sent via Hub API (not S3)
- Verify endpoint confirms upload integrity

### Part Size Constraints

Part size is typically server-defined:
- HuggingFace: 64MB
- AWS S3: 5MB minimum, configurable
- GCS: 256KB minimum

S3impleClient uses server-provided part size; you cannot override it.

## Limitations

1. **Memory Usage**: Large chunks require RAM proportional to workers × prefetch × part_size
2. **Part Size Fixed**: Server determines part size, not client
3. **File Object Uploads**: Pipelining requires seekable file (path-based uploads preferred)
4. **Small Files**: Single-part upload used for files smaller than part size

## References

- [AWS S3 Multipart Upload](https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpuoverview.html)
- [S3 API - CompleteMultipartUpload](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CompleteMultipartUpload.html)
- [HuggingFace Hub LFS](https://huggingface.co/docs/hub/repositories-getting-started)
