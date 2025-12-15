"""
Command-line interface for S3impleClient.
"""

import argparse
import sys
from pathlib import Path

from .download import download, DownloadConfig, configure


def main():
    parser = argparse.ArgumentParser(
        prog="s3c",
        description="S3impleClient - Fast parallel HTTP/S3 downloader",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Download command
    dl_parser = subparsers.add_parser(
        "download", aliases=["dl"], help="Download a file"
    )
    dl_parser.add_argument("url", help="URL to download")
    dl_parser.add_argument(
        "dest", nargs="?", help="Destination path (default: current dir)"
    )
    dl_parser.add_argument("-o", "--output", help="Output filename")
    dl_parser.add_argument(
        "-w", "--workers", type=int, default=8, help="Max parallel workers (default: 8)"
    )
    dl_parser.add_argument(
        "-c",
        "--chunk-size",
        type=int,
        default=10,
        help="Chunk size in MB (default: 10)",
    )
    dl_parser.add_argument(
        "-q", "--quiet", action="store_true", help="Suppress progress bar"
    )
    dl_parser.add_argument(
        "-H",
        "--header",
        action="append",
        help="Additional header (format: 'Key: Value')",
    )

    args = parser.parse_args()

    match args.command:
        case "download" | "dl":
            run_download(args)
        case None:
            parser.print_help()
            sys.exit(1)
        case _:
            parser.print_help()
            sys.exit(1)


def run_download(args):
    # Parse headers
    headers: dict[str, str] = {}
    if args.header:
        for h in args.header:
            if ": " in h:
                key, value = h.split(": ", 1)
                headers[key] = value

    # Configure downloader
    config = DownloadConfig(
        max_workers=args.workers,
        chunk_size=args.chunk_size * 1024 * 1024,
    )
    configure(config)

    # Determine destination
    if args.output:
        dest = Path(args.output)
    elif args.dest:
        dest = Path(args.dest)
    else:
        # Extract filename from URL
        from urllib.parse import urlparse, unquote

        parsed = urlparse(args.url)
        filename = unquote(parsed.path.split("/")[-1]) or "download"
        dest = Path(filename)

    # Run download
    result = download(
        url=args.url,
        dest=dest,
        headers=headers if headers else None,
        show_progress=not args.quiet,
    )

    if result.success:
        print(f"Downloaded: {result.path} ({result.total_bytes:,} bytes)")
        sys.exit(0)
    else:
        print(f"Download failed: {result.error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
