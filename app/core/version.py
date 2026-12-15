"""Version metadata utilities (application version, git SHA, model version)."""

from __future__ import annotations

import os
import subprocess
from functools import lru_cache

from app.core.config import PROJECT_ROOT, get_settings


@lru_cache(maxsize=1)
def get_git_commit_sha() -> str:
    """Return commit SHA from build/runtime env (GIT_COMMIT_SHA / RENDER_GIT_COMMIT) or local .git, else 'unavailable'."""
    env_sha = (
        os.getenv("GIT_COMMIT_SHA")
        or os.getenv("RENDER_GIT_COMMIT")
        or get_settings().git_commit_sha
        or ""
    ).strip()
    if env_sha and env_sha.lower() != "unavailable":
        return env_sha[:12]

    if not (PROJECT_ROOT / ".git").exists():
        return "unavailable"
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        sha = result.stdout.strip()
        if result.returncode == 0 and sha:
            return sha
    except Exception:
        pass
    return "unavailable"
