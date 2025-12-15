# S3impleClient

A simple, fast, and robust async S3/HTTP downloader with parallel range requests.

## Features

- **Parallel Downloads**: Splits large files into chunks and downloads them concurrently
- **Async/Sync Support**: Use in both async and synchronous contexts
- **HuggingFace Hub Integration**: Patch `huggingface_hub` for faster model downloads
- **Progress Tracking**: Built-in tqdm progress bars with `[S3C]` prefix
- **Automatic Fallback**: Falls back to single-stream for servers without range support
- **Retry Logic**: Exponential backoff retry for failed chunks

## Installation

```bash
pip install s3impleclient
```

With optional dependencies:
```bash
# For Jupyter notebook support
pip install s3impleclient[jupyter]

# For HuggingFace Hub integration
pip install s3impleclient[hf]

# All optional dependencies
pip install s3impleclient[all]
```

## Quick Start

### Basic Download

```python
import s3impleclient as s3c

# Synchronous download
result = s3c.download(
    url="https://example.com/large-file.bin",
    dest="./downloads/file.bin",
)

if result.success:
    print(f"Downloaded {result.total_bytes:,} bytes")
```

### Async Download

```python
import asyncio
import s3impleclient as s3c

async def main():
    result = await s3c.download_async(
        url="https://example.com/large-file.bin",
        dest="./downloads/file.bin",
    )
    print(f"Success: {result.success}")

asyncio.run(main())
```

### HuggingFace Hub Integration

```python
import s3impleclient as s3c
from huggingface_hub import hf_hub_download

# Patch huggingface_hub to use parallel downloads
s3c.patch_huggingface_hub()

# Downloads now use S3impleClient (look for [S3C] in progress bar)
path = hf_hub_download(
    repo_id="KBlueLeaf/HDM-xut-340M-anime",
    filename="hdm-xut-340M-1024px-note.safetensors",
)

# Restore original behavior
s3c.unpatch_huggingface_hub()
```

### Custom Configuration

```python
import s3impleclient as s3c

# Configure default settings
s3c.configure(s3c.DownloadConfig(
    max_workers=16,           # Parallel connections
    chunk_size=20_000_000,    # 20MB chunks
    timeout=60.0,             # Connection timeout
))

# Or use custom downloader
downloader = s3c.Downloader(s3c.DownloadConfig(
    max_workers=8,
    chunk_size=10_000_000,
))
```

## CLI Usage

```bash
# Basic download
s3c download https://example.com/file.bin

# With output path
s3c download https://example.com/file.bin -o ./myfile.bin

# Custom workers and chunk size (MB)
s3c download https://example.com/file.bin -w 16 -c 20

# Quiet mode
s3c download https://example.com/file.bin -q
```

## How It Works

S3impleClient uses HTTP Range requests to download files in parallel:

1. **Probe**: Send HEAD request to check server capabilities
2. **Shard**: Split file into chunks based on `chunk_size` and `max_workers`
3. **Download**: Fetch all chunks concurrently with `asyncio`
4. **Assemble**: Write chunks to correct file positions

```
File: 100MB, Workers: 4
├── Shard 0: bytes=0-25MB      ─┐
├── Shard 1: bytes=25-50MB      ├── Concurrent
├── Shard 2: bytes=50-75MB      │
└── Shard 3: bytes=75-100MB    ─┘
```

For servers without range support, falls back to single-stream download.

## Documentation

- [Parallel Range Downloads](docs/concept/parallel-range-downloads.md) - How parallel downloads work
- [HuggingFace Hub Flow](docs/concept/huggingface-hub-download-flow.md) - Integration details
- [Architecture](docs/impl/architecture.md) - Code structure
- [API Reference](docs/impl/api-reference.md) - Full API documentation

## Examples

See the [examples/](examples/) directory:
- `basic_download.py` - Sync and async usage
- `huggingface_download.py` - HuggingFace Hub integration
- `huggingface_patch.py` - Patching details
- `progress_callback.py` - Custom progress tracking

## License

Apache-2.0
