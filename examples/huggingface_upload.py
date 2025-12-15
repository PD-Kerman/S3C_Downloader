"""
Example: HuggingFace Hub upload with S3impleClient patch.

This example shows how to use S3impleClient to speed up HuggingFace uploads
by using parallel multipart uploads instead of sequential ones.
"""

import logging
import os
import secrets
import tempfile
from pathlib import Path

# Patch BEFORE importing huggingface_hub functions
import s3impleclient as s3c

# Enable logging to see upload details
s3c.configure_logging(logging.INFO)

# Patch uploads (and optionally downloads)
s3c.patch_huggingface_hub_upload(
    s3c.UploadConfig(
        max_workers_per_file=32,  # Parallel parts per file
        max_file_concurrency=4,  # Upload 4 files at once
        prefetch_factor=2,  # Read 32*2=64 parts at once
    )
)

# Or patch both download and upload:
# s3c.patch_all()

from huggingface_hub import HfApi, create_repo


def create_test_files(directory: Path, num_files: int = 3, size_mb: int = 10):
    """Create test files for upload demonstration."""
    directory.mkdir(parents=True, exist_ok=True)

    for i in range(num_files):
        file_path = directory / f"test_file_{i}.bin"
        with open(file_path, "wb") as f:
            # Write random bytes at start to ensure unique hash each run
            f.write(secrets.token_bytes(64))
            # Fill rest with deterministic data
            chunk = bytes(range(256)) * 4096  # 1MB chunk
            for _ in range(size_mb):
                f.write(chunk)
        print(f"Created: {file_path} ({size_mb}MB)")

    return list(directory.glob("*.bin"))


def example_upload_folder():
    """Upload a folder to HuggingFace Hub using patched parallel uploads."""
    print("=== HuggingFace Upload with S3impleClient ===\n")

    # Check if patched
    print(f"Upload patched: {s3c.is_upload_patched()}")

    # Get token from environment
    token = os.environ.get("HF_TOKEN")
    if not token:
        print("Set HF_TOKEN environment variable to run this example")
        print("Example: export HF_TOKEN=hf_xxxxx")
        return

    api = HfApi()

    # Create temporary directory with test files
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        test_files = create_test_files(tmpdir, num_files=8, size_mb=1000)

        print(f"\nCreated {len(test_files)} test files")

        # Create or get repo (use your own repo)
        repo_id = "KBlueLeaf/s3c-upload-test"  # Change this!

        try:
            create_repo(repo_id, repo_type="model", exist_ok=True, token=token)
            print(f"Using repo: {repo_id}")
        except Exception as e:
            print(f"Could not create repo: {e}")
            print("Make sure to change repo_id to your own username")
            return

        # Upload folder - this will use S3impleClient's parallel uploads
        print("\nUploading files (watch for [S3C] prefix in progress)...")

        api.upload_folder(
            folder_path=str(tmpdir),
            repo_id=repo_id,
            repo_type="model",
            token=token,
        )

        print("\nUpload complete!")


def example_upload_file():
    """Upload a single file to HuggingFace Hub."""
    print("\n=== Single File Upload ===\n")

    token = os.environ.get("HF_TOKEN")
    if not token:
        print("Set HF_TOKEN environment variable")
        return

    api = HfApi()

    with tempfile.TemporaryDirectory() as tmpdir:
        # Create a larger test file to trigger multipart
        test_file = Path(tmpdir) / "large_model.bin"
        print("Creating 2000MB test file...")

        with open(test_file, "wb") as f:
            # Write random bytes at start to ensure unique hash each run
            f.write(secrets.token_bytes(64))
            # Fill rest with deterministic data
            chunk = bytes(range(256)) * 4096
            for _ in range(2000):
                f.write(chunk)

        repo_id = "KBlueLeaf/s3c-upload-test"  # Change this!

        print(f"\nUploading {test_file.name} to {repo_id}...")

        api.upload_file(
            path_or_fileobj=str(test_file),
            path_in_repo="large_model.bin",
            repo_id=repo_id,
            repo_type="model",
            token=token,
        )

        print("Upload complete!")


def show_patch_status():
    """Show current patch status."""
    print("\n=== Patch Status ===")
    print(f"Download patched: {s3c.is_patched()}")
    print(f"Upload patched: {s3c.is_upload_patched()}")


if __name__ == "__main__":
    show_patch_status()

    # Uncomment to run examples (requires HF_TOKEN and valid repo_id):
    # example_upload_folder()
    example_upload_file()

    # print("\nTo run the examples:")
    # print("1. Set HF_TOKEN environment variable")
    # print("2. Change repo_id in the code to your username")
    # print("3. Uncomment the example calls")

    # Cleanup
    s3c.unpatch_huggingface_hub_upload()
    print(f"\nAfter unpatch - Upload patched: {s3c.is_upload_patched()}")
