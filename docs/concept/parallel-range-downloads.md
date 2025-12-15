# Parallel Range Downloads

## Overview

HTTP/1.1 introduced the `Range` header (RFC 7233) which allows clients to request specific byte ranges of a resource. This enables parallel downloading by splitting a file into multiple chunks and downloading them concurrently.

## How It Works

### 1. Capability Detection

Before attempting parallel downloads, we probe the server to check:

1. **Accept-Ranges header**: Server explicitly declares range support
   ```
   Accept-Ranges: bytes
   ```

2. **206 Partial Content**: Server responds with 206 status to range requests
   ```
   GET /file HTTP/1.1
   Range: bytes=0-0

   HTTP/1.1 206 Partial Content
   Content-Range: bytes 0-0/1000000
   ```

3. **Content-Length**: Required to calculate shard boundaries
   ```
   Content-Length: 1000000
   ```

### 2. Sharding Strategy

Given a file of size `N` bytes and `W` workers:

```
shard_count = min(W, ceil(N / chunk_size))
shard_size = N / shard_count  (distributed evenly)
```

Example for 100MB file with 8 workers and 10MB chunks:
```
Shard 0: bytes=0-12499999
Shard 1: bytes=12500000-24999999
Shard 2: bytes=25000000-37499999
...
Shard 7: bytes=87500000-99999999
```

### 3. Parallel Execution

Each shard is downloaded concurrently:

```
┌─────────┐     ┌─────────────┐
│ Shard 0 │────►│ Connection 1│────►│
├─────────┤     ├─────────────┤     │
│ Shard 1 │────►│ Connection 2│────►│     ┌──────────┐
├─────────┤     ├─────────────┤     ├────►│  File    │
│ Shard 2 │────►│ Connection 3│────►│     │ (merged) │
├─────────┤     ├─────────────┤     │     └──────────┘
│   ...   │     │     ...     │     │
└─────────┘     └─────────────┘     │
```

### 4. File Assembly

Two strategies for assembling shards:

**In-memory assembly** (our approach for bounded shards):
- Each shard buffers its data in memory
- Uses file lock to seek and write to correct position
- Works well when shard size is bounded (e.g., 10MB)

**Streaming assembly**:
- Write shards to temp files
- Merge at the end
- Better for very large shards but adds I/O overhead

## Why Parallel Downloads Are Faster

### TCP Slow Start

TCP connections start with a small congestion window and gradually increase throughput. Multiple connections reach full speed independently:

```
Single connection:     ____/‾‾‾‾‾‾‾‾‾‾‾‾‾
Multiple connections:  ____/‾‾‾‾‾‾‾‾‾‾‾‾‾
                      ____/‾‾‾‾‾‾‾‾‾‾‾‾‾
                      ____/‾‾‾‾‾‾‾‾‾‾‾‾‾
Combined throughput:   ____/‾‾‾‾‾‾‾‾‾‾‾‾‾ (higher)
```

### Bandwidth Utilization

- CDNs may throttle individual connections
- Multiple connections can saturate available bandwidth
- Geographic distribution: CDN edge servers may serve different ranges

### Resilience

- Single connection failure only affects one shard
- Retry individual shards without restarting entire download

## S3 and CDN Considerations

### AWS S3

- Full range request support
- Presigned URLs work with range requests
- No per-connection throttling (but bucket-level limits exist)

### CloudFront / CDN

- Most CDNs support range requests
- Edge caching works per-range
- Some CDNs optimize parallel requests

### HuggingFace Hub

- Uses CloudFront for LFS files
- Presigned URLs redirect from `huggingface.co` to CDN
- Range requests fully supported

## Limitations

1. **Server Support**: Not all servers support range requests
2. **Connection Overhead**: Too many connections can be counterproductive
3. **Small Files**: Overhead exceeds benefit for files < chunk_size
4. **Resume Complexity**: Parallel downloads make resume harder

## References

- [RFC 7233 - Range Requests](https://tools.ietf.org/html/rfc7233)
- [HTTP Range Requests - MDN](https://developer.mozilla.org/en-US/docs/Web/HTTP/Range_requests)
- [TCP Slow Start](https://en.wikipedia.org/wiki/TCP_congestion_control#Slow_start)
