"""Deploy DeliverIQ AI directly to a Hugging Face Space without GitHub.

Rebuilds `hf_space_bundle/` and uploads it to Hugging Face Spaces (Docker SDK)
using your Hugging Face access token (HF_TOKEN env var or interactive prompt).
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.prepare_hf_bundle import BUNDLE_DIR, build_hf_bundle


def main() -> int:
    parser = argparse.ArgumentParser(description="Deploy DeliverIQ AI to Hugging Face Spaces without GitHub.")
    parser.add_argument(
        "--repo-id",
        default="deliveriq-ai",
        help="Target Space ID ('<hf_username>/<space_name>' or just '<space_name>'; defaults to 'deliveriq-ai').",
    )
    parser.add_argument("--private", action="store_true", help="Create the Space as private.")
    args = parser.parse_args()

    try:
        from huggingface_hub import HfApi, get_token
    except ImportError:
        print("Installing/requiring huggingface_hub: run `.venv\\Scripts\\pip install huggingface_hub` first.")
        return 1

    token = (
        os.getenv("HF_TOKEN")
        or get_token()
        or getpass.getpass("Enter your Hugging Face Write Token (from huggingface.co/settings/tokens): ")
    )
    if not token.strip():
        print("Error: empty Hugging Face token.")
        return 1

    summary = build_hf_bundle()
    print(f"Built clean HF bundle: {summary['file_count']} files ({summary['total_mb']} MB)")

    api = HfApi(token=token.strip())
    repo_id = args.repo_id.strip()
    if "/" not in repo_id:
        username = api.whoami()["name"]
        repo_id = f"{username}/{repo_id}"

    api.create_repo(
        repo_id=repo_id,
        repo_type="space",
        space_sdk="docker",
        private=args.private,
        exist_ok=True,
    )
    api.upload_folder(
        folder_path=str(BUNDLE_DIR),
        repo_id=repo_id,
        repo_type="space",
        commit_message="Deploy DeliverIQ AI Streamlit Space (Docker SDK)",
    )
    print(f"Upload complete! View live build & app at: https://huggingface.co/spaces/{repo_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
