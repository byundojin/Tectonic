from __future__ import annotations

from pathlib import Path


def ensure_dirs(state_dir: Path, workspace_path: Path) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    workspace_path.mkdir(parents=True, exist_ok=True)
