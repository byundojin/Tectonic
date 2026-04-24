from __future__ import annotations

import json
import logging
import os
import subprocess
from pathlib import Path

from botrunner.errors import ClaudeExecError


def run(
    prompt: str,
    *,
    session_id: str | None,
    workspace_path: Path,
    timeout_sec: int,
    model: str | None = None,
    max_turns: int | None = None,
    permission_mode: str = "acceptEdits",
    extra_env: dict[str, str] | None = None,
) -> tuple[str, str]:
    logger = logging.getLogger("botrunner")

    cmd = [
        "claude",
        "-p",
        prompt,
        "--output-format",
        "json",
        "--permission-mode",
        permission_mode,
    ]
    if model:
        cmd += ["--model", model]
    if max_turns is not None:
        cmd += ["--max-turns", str(max_turns)]
    if session_id:
        cmd += ["--resume", session_id]

    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)

    resume_path = "A" if session_id else "new"
    logger.info(
        "claude_spawn cwd=%s session_id=%s resume_path=%s model=%s max_turns=%s permission_mode=%s",
        workspace_path,
        session_id or "-",
        resume_path,
        model or "default",
        max_turns if max_turns is not None else "-",
        permission_mode,
    )

    try:
        result = subprocess.run(
            cmd,
            cwd=str(workspace_path),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
    except subprocess.TimeoutExpired as e:
        raise ClaudeExecError(f"claude timeout after {timeout_sec}s") from e
    except FileNotFoundError as e:
        raise ClaudeExecError("claude CLI not on PATH") from e

    if result.returncode != 0:
        raise ClaudeExecError(
            f"claude exit {result.returncode}",
            exit_code=result.returncode,
            stderr=result.stderr,
        )

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as e:
        raise ClaudeExecError(
            f"claude stdout not JSON: {e}",
            stderr=result.stdout[:500],
        ) from e

    response_text = data.get("result") or data.get("response") or ""
    new_session_id = data.get("session_id") or session_id or ""

    if not response_text:
        raise ClaudeExecError(
            "claude response empty",
            stderr=json.dumps(data)[:500],
        )
    if not new_session_id:
        raise ClaudeExecError(
            "claude did not return session_id",
            stderr=json.dumps(data)[:500],
        )

    return response_text, new_session_id
