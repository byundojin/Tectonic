from __future__ import annotations

from pathlib import Path


class Session:
    def __init__(self, state_dir: Path) -> None:
        self._path = state_dir / "session_id.txt"

    def load(self) -> str | None:
        if not self._path.exists():
            return None
        val = self._path.read_text().strip()
        return val or None

    def save(self, session_id: str) -> None:
        self._path.write_text(session_id + "\n")
