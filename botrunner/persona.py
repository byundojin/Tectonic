from __future__ import annotations

from pathlib import Path

from botrunner.errors import PersonaError


def load(state_dir: Path) -> str:
    path = state_dir / "persona.md"
    if not path.exists():
        raise PersonaError(f"persona file missing: {path}")
    content = path.read_text()
    if not content.strip():
        raise PersonaError(f"persona file empty: {path}")
    return content
