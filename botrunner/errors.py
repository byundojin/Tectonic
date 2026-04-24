from __future__ import annotations


class BotRunnerError(Exception):
    pass


class ConfigError(BotRunnerError):
    pass


class PersonaError(BotRunnerError):
    pass


class ClaudeExecError(BotRunnerError):
    def __init__(
        self,
        message: str,
        *,
        exit_code: int | None = None,
        stderr: str | None = None,
    ) -> None:
        super().__init__(message)
        self.exit_code = exit_code
        self.stderr = stderr
