from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

from botrunner.errors import ConfigError


@dataclass(frozen=True)
class OrgantConfig:
    organt_name: str
    display_name: str
    role_mentions: list[str]
    workspace_path: Path
    claude_timeout_sec: int
    event_queue_maxsize: int

    claude_model: str | None
    claude_max_turns: int | None
    claude_permission_mode: str

    discord_token: str
    discord_guild_id: str | None
    github_token: str
    github_repo_owner: str | None
    github_repo_name: str | None

    log_level: str
    log_dir: Path
    state_dir: Path


def _load_team_toml(root: Path) -> dict:
    path = root / "tectonic.toml"
    if not path.exists():
        return {}
    with path.open("rb") as f:
        return tomllib.load(f)


def _load_organt_secrets(organt_dir: Path) -> dict[str, str]:
    env_path = organt_dir / ".env"
    if not env_path.exists():
        raise ConfigError(f"organt secrets not found: {env_path}")
    values = dotenv_values(env_path)
    return {k: v for k, v in values.items() if v is not None}


def load(organt_name: str, *, project_root: Path | None = None) -> OrgantConfig:
    root = project_root or Path.cwd()

    team = _load_team_toml(root)
    team_section = team.get("team", {})
    runtime_section = team.get("runtime", {})

    organt_dir = root / "organts" / organt_name
    toml_path = organt_dir / "config.toml"
    if not toml_path.exists():
        raise ConfigError(f"config not found: {toml_path}")
    with toml_path.open("rb") as f:
        data = tomllib.load(f)

    secrets = _load_organt_secrets(organt_dir)

    discord_token = secrets.get("DISCORD_TOKEN", "")
    if not discord_token:
        raise ConfigError(
            f"DISCORD_TOKEN missing in {organt_dir / '.env'}"
        )

    workspace_dir_name = runtime_section.get("workspace_dir", "workspace")
    workspace_path = root / data.get("workspace_path", workspace_dir_name)

    claude_section = data.get("claude", {})
    raw_max_turns = claude_section.get("max_turns")

    return OrgantConfig(
        organt_name=organt_name,
        display_name=data.get("display_name", organt_name),
        role_mentions=list(data.get("role_mentions", [])),
        workspace_path=workspace_path,
        claude_timeout_sec=int(data.get("claude_timeout_sec", 600)),
        event_queue_maxsize=int(data.get("event_queue_maxsize", 10)),
        claude_model=claude_section.get("model") or None,
        claude_max_turns=int(raw_max_turns) if raw_max_turns is not None else None,
        claude_permission_mode=claude_section.get("permission_mode", "acceptEdits"),
        discord_token=discord_token,
        discord_guild_id=team_section.get("discord_guild_id") or None,
        github_token=secrets.get("GITHUB_TOKEN", ""),
        github_repo_owner=team_section.get("github_repo_owner") or None,
        github_repo_name=team_section.get("github_repo_name") or None,
        log_level=runtime_section.get("log_level", "INFO"),
        log_dir=root / "logs",
        state_dir=organt_dir,
    )
