"""
Example: Patching HuggingFace Hub for faster downloads.

This example shows how to patch huggingface_hub's http_get function
to use S3impleClient's parallel downloader.
"""

import s3impleclient as s3c


def example_patch_hf_hub():
    """Patch HuggingFace Hub and download a model."""

    # Apply the patch
    success = s3c.patch_huggingface_hub(
        config=s3c.DownloadConfig(
            max_workers=8,
            chunk_size=10 * 1024 * 1024,  # 10MB
        )
    )

    if not success:
        print("Failed to patch (already patched or huggingface_hub not installed)")
        return

    print("HuggingFace Hub patched successfully!")
    print(f"Patch status: {s3c.is_patched()}")

    try:
        # Now use huggingface_hub normally - it will use our fast downloader
        from huggingface_hub import hf_hub_download

        # Download a small file as example
        path = hf_hub_download(
            repo_id="gpt2",
            filename="config.json",
        )
        print(f"Downloaded to: {path}")

    finally:
        # Restore original behavior
        s3c.unpatch_huggingface_hub()
        print(f"Unpatched. Status: {s3c.is_patched()}")


def example_context_manager():
    """Use patch as a context manager pattern."""

    class HFPatch:
        def __init__(self, config=None):
            self.config = config

        def __enter__(self):
            s3c.patch_huggingface_hub(self.config)
            return self

        def __exit__(self, *args):
            s3c.unpatch_huggingface_hub()

    # Use the patch temporarily
    with HFPatch(s3c.DownloadConfig(max_workers=16)):
        print(f"Inside context: patched = {s3c.is_patched()}")
        # Your HuggingFace downloads here...

    print(f"Outside context: patched = {s3c.is_patched()}")


if __name__ == "__main__":
    print("=== HuggingFace Hub Patch Example ===\n")

    # Check if huggingface_hub is installed
    try:
        import huggingface_hub

        print(f"huggingface_hub version: {huggingface_hub.__version__}\n")
        example_patch_hf_hub()
        print("\n")
        example_context_manager()
    except ImportError:
        print(
            "huggingface_hub not installed. Install with: pip install huggingface_hub"
        )
