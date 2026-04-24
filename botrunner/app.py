from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import sys

import discord

from botrunner import config as config_module
from botrunner import discord_client, logging_config, persona as persona_module, state as state_module
from botrunner.errors import BotRunnerError
from botrunner.session import Session


async def _run_bot(cfg: config_module.OrgantConfig, session: Session, persona_text: str) -> None:
    logger = logging.getLogger("botrunner")
    bot = discord_client.build_bot(cfg, session, persona_text)

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def _on_signal() -> None:
        logger.info("shutdown_signal_received")
        stop_event.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, _on_signal)
        except NotImplementedError:
            pass

    start_task = asyncio.create_task(bot.start(cfg.discord_token))
    stop_task = asyncio.create_task(stop_event.wait())

    done, pending = await asyncio.wait(
        {start_task, stop_task},
        return_when=asyncio.FIRST_COMPLETED,
    )

    if stop_task in done:
        if not bot.is_closed():
            await bot.close()
        for task in pending:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
    else:
        for task in pending:
            task.cancel()
        for task in done:
            exc = task.exception()
            if exc is not None:
                raise exc

    logger.info("shutdown_complete")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tectonic botrunner")
    parser.add_argument("--organt", required=True)
    args = parser.parse_args(argv)

    try:
        cfg = config_module.load(args.organt)
    except BotRunnerError as e:
        print(f"config load failed: {e}", file=sys.stderr)
        return 2

    logger = logging_config.setup(cfg.organt_name, cfg.log_dir, cfg.log_level)
    logger.info("startup_begin")

    try:
        state_module.ensure_dirs(cfg.state_dir, cfg.workspace_path)
    except OSError as e:
        logger.error("state_dir_create_failed err=%s", e)
        return 2

    session = Session(cfg.state_dir)

    try:
        persona_text = persona_module.load(cfg.state_dir)
    except BotRunnerError as e:
        logger.error("persona_load_failed err=%s", e)
        return 2

    logger.info("startup_complete")

    try:
        asyncio.run(_run_bot(cfg, session, persona_text))
    except discord.LoginFailure as e:
        logger.error("discord_login_failed err=%s", e)
        return 1
    except KeyboardInterrupt:
        logger.info("keyboard_interrupt")
        return 130
    except Exception:  # noqa: BLE001
        logger.exception("runtime_unhandled")
        return 3

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
