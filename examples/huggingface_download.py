"""
Example: Download files from HuggingFace Hub using S3impleClient patch.

This example downloads a thumbnail image from KBlueLeaf/HDM-xut-340M-anime.
"""

import s3impleclient as s3c


def download_hf_file():
    """Download a file from HuggingFace Hub with patched downloader."""

    print("=== HuggingFace Hub Download Example ===\n")

    # Apply the patch with custom config
    patched = s3c.patch_huggingface_hub(
        config=s3c.DownloadConfig(
            max_workers=8,
            chunk_size=4 * 1024 * 1024,  # 4MB chunks
        )
    )

    if not patched:
        print(
            "Warning: Could not patch (already patched or huggingface_hub not installed)"
        )

    try:
        from huggingface_hub import hf_hub_download

        # Download thumbnail from KBlueLeaf/HDM-xut-340M-anime
        print("Downloading images/thumbnail.webp from KBlueLeaf/HDM-xut-340M-anime...")
        print("(You should see [S3C] prefix in progress bar)\n")

        path = hf_hub_download(
            repo_id="KBlueLeaf/HDM-xut-340M-anime",
            filename="images/thumbnail.webp",
            force_download=True,
        )

        print(f"\nDownloaded to: {path}")

        # Show file info
        import os

        size = os.path.getsize(path)
        print(f"File size: {size:,} bytes")

    except ImportError:
        print("huggingface_hub not installed!")
        print("Install with: pip install huggingface_hub")
    except Exception as e:
        print(f"Download failed: {e}")
    finally:
        # Restore original
        s3c.unpatch_huggingface_hub()
        print(f"\nPatch restored. Status: patched={s3c.is_patched()}")


def download_model_file():
    """Download a larger model file to demonstrate parallel download."""

    print("\n=== Downloading Model File ===\n")

    s3c.patch_huggingface_hub(
        config=s3c.DownloadConfig(
            max_workers=8,
            chunk_size=4 * 1024 * 1024,  # 4MB chunks
        )
    )

    try:
        from huggingface_hub import hf_hub_download

        # Download a model config (small file - will use single stream)
        print("Downloading config.json (small file)...")
        path = hf_hub_download(
            repo_id="KBlueLeaf/HDM-xut-340M-anime",
            filename="transformer/config.json",
            force_download=True,
        )
        print(f"Config downloaded to: {path}\n")

        # For larger files (like model weights), parallel download kicks in
        print("Downloading model weights (large file - parallel download)...")
        path = hf_hub_download(
            repo_id="KBlueLeaf/HDM-xut-340M-anime",
            filename="hdm-xut-340M-1024px-note.safetensors",
            force_download=True,
        )
        print(f"Model downloaded to: {path}")

    except ImportError:
        print("huggingface_hub not installed!")
    except Exception as e:
        print(f"Download failed: {e}")
    finally:
        s3c.unpatch_huggingface_hub()


if __name__ == "__main__":
    download_hf_file()
    download_model_file()
