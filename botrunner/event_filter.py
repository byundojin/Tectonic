from __future__ import annotations

import discord


def is_for_self(
    message: discord.Message,
    *,
    bot_user: discord.ClientUser,
    role_mentions: list[str],
) -> bool:
    if message.author.id == bot_user.id:
        return False
    if message.author.bot:
        return False

    if bot_user in message.mentions:
        return True

    lowered = (message.content or "").lower()
    for tag in role_mentions:
        if tag.lower() in lowered:
            return True

    return False
