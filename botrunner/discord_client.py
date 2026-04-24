from __future__ import annotations

import asyncio
import logging

import discord
from discord.ext import commands

from botrunner import claude_exec, event_filter
from botrunner.config import OrgantConfig
from botrunner.errors import ClaudeExecError
from botrunner.session import Session


DISCORD_MESSAGE_LIMIT = 2000


def build_bot(config: OrgantConfig, session: Session, persona_text: str) -> commands.Bot:
    logger = logging.getLogger("botrunner")

    intents = discord.Intents.default()
    intents.message_content = True
    intents.guild_messages = True
    intents.guilds = True

    bot = commands.Bot(command_prefix="!", intents=intents)
    event_queue: asyncio.Queue[discord.Message] = asyncio.Queue(
        maxsize=config.event_queue_maxsize
    )

    @bot.event
    async def on_ready() -> None:
        logger.info(
            "ready user=%s id=%s guilds=%d",
            bot.user,
            bot.user.id if bot.user else "-",
            len(bot.guilds),
        )
        bot.loop.create_task(
            _event_worker(event_queue, config, session, persona_text)
        )

    @bot.event
    async def on_message(message: discord.Message) -> None:
        if bot.user is None:
            return
        if not event_filter.is_for_self(
            message,
            bot_user=bot.user,
            role_mentions=config.role_mentions,
        ):
            return
        try:
            await message.add_reaction("👀")
        except discord.HTTPException:
            logger.debug("reaction_failed message_id=%s", message.id)
        try:
            event_queue.put_nowait(message)
            logger.info(
                "event_queued channel=%s author=%s qsize=%d",
                getattr(message.channel, "name", message.channel.id),
                message.author,
                event_queue.qsize(),
            )
        except asyncio.QueueFull:
            logger.warning("event_queue_full channel=%s", message.channel.id)
            await _safe_reply(message, "이벤트 큐 초과. 잠시 후 다시 시도.")

    @bot.event
    async def on_disconnect() -> None:
        logger.warning("gateway_disconnect")

    @bot.event
    async def on_resumed() -> None:
        logger.info("gateway_resumed")

    return bot


async def _event_worker(
    queue: asyncio.Queue[discord.Message],
    config: OrgantConfig,
    session: Session,
    persona_text: str,
) -> None:
    logger = logging.getLogger("botrunner")
    while True:
        message = await queue.get()
        try:
            await _handle_message(message, config, session, persona_text)
        except ClaudeExecError as e:
            logger.error(
                "claude_failed message_id=%s exit_code=%s err=%s",
                message.id,
                e.exit_code,
                e,
            )
            await _safe_reply(message, f"Claude 실행 실패: {e}")
        except Exception as e:  # noqa: BLE001
            logger.exception("event_worker_unhandled message_id=%s", message.id)
            await _safe_reply(message, f"처리 중 예외: {type(e).__name__}")
        finally:
            queue.task_done()


async def _handle_message(
    message: discord.Message,
    config: OrgantConfig,
    session: Session,
    persona_text: str,
) -> None:
    logger = logging.getLogger("botrunner")

    session_id = session.load()
    prompt = _compose_prompt(message, persona_text)

    extra_env: dict[str, str] = {}
    if config.github_token:
        extra_env["GITHUB_TOKEN"] = config.github_token
    author_name = f"Tectonic {config.display_name} ({config.organt_name}) Organt"
    author_email = f"{config.organt_name}-organt@tectonic.local"
    extra_env["GIT_AUTHOR_NAME"] = author_name
    extra_env["GIT_AUTHOR_EMAIL"] = author_email
    extra_env["GIT_COMMITTER_NAME"] = author_name
    extra_env["GIT_COMMITTER_EMAIL"] = author_email

    loop = asyncio.get_running_loop()
    async with message.channel.typing():
        response_text, new_session_id = await loop.run_in_executor(
            None,
            lambda: claude_exec.run(
                prompt,
                session_id=session_id,
                workspace_path=config.workspace_path,
                timeout_sec=config.claude_timeout_sec,
                model=config.claude_model,
                max_turns=config.claude_max_turns,
                permission_mode=config.claude_permission_mode,
                extra_env=extra_env,
            ),
        )

    if new_session_id and new_session_id != session_id:
        session.save(new_session_id)
        logger.info("session_saved session_id=%s", new_session_id)

    await _send_response(message, response_text)
    logger.info(
        "discord_send channel=%s bytes=%d",
        getattr(message.channel, "name", message.channel.id),
        len(response_text),
    )


def _compose_prompt(message: discord.Message, persona_text: str) -> str:
    channel_name = getattr(message.channel, "name", str(message.channel.id))
    return (
        f"{persona_text}\n\n"
        f"---\n\n"
        f"[Discord 이벤트]\n"
        f"channel: {channel_name}\n"
        f"author: {message.author}\n"
        f"content:\n{message.content}\n"
        f"---\n\n"
        f"위 이벤트에 응답하라. 응답 텍스트가 Discord로 그대로 송신된다."
    )


async def _send_response(message: discord.Message, text: str) -> None:
    if not text:
        return
    chunks = [
        text[i : i + DISCORD_MESSAGE_LIMIT]
        for i in range(0, len(text), DISCORD_MESSAGE_LIMIT)
    ]
    for chunk in chunks:
        await message.channel.send(chunk)


async def _safe_reply(message: discord.Message, text: str) -> None:
    try:
        await message.channel.send(text[:DISCORD_MESSAGE_LIMIT])
    except Exception:  # noqa: BLE001
        logging.getLogger("botrunner").exception("safe_reply_failed")
