"""Multi-channel Telegram publisher.

Uses ``python-telegram-bot``'s ``telegram.Bot`` async API directly (no full
Application / handler) so we can post from background tasks without the
overhead of running a long-lived bot loop.
"""

from __future__ import annotations

from dataclasses import dataclass

from afp.config import get_settings
from afp.logger import get_logger

log = get_logger("telegram")


@dataclass
class DeliveryResult:
    chat_id: str
    success: bool
    message_id: int | None = None
    error: str | None = None


class TelegramPublisher:
    """Send messages to multiple channels using a single bot."""

    def __init__(self, bot_token: str | None = None) -> None:
        self._token = bot_token or get_settings().telegram_bot_token
        self._bot = None
        if self._token:
            try:
                from telegram import Bot  # type: ignore

                self._bot = Bot(token=self._token)
            except Exception as exc:  # pragma: no cover
                log.warning("Telegram Bot init failed: {}", exc)

    def configured(self) -> bool:
        return self._bot is not None

    async def send_message(
        self,
        chat_id: str,
        text: str,
        parse_mode: str | None = "HTML",
        disable_web_page_preview: bool = True,
    ) -> DeliveryResult:
        if not self._bot:
            return DeliveryResult(chat_id=chat_id, success=False, error="bot not configured")
        try:
            msg = await self._bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode=parse_mode,
                disable_web_page_preview=disable_web_page_preview,
            )
            return DeliveryResult(chat_id=chat_id, success=True, message_id=msg.message_id)
        except Exception as exc:
            log.warning("telegram send_message({}) failed: {}", chat_id, exc)
            return DeliveryResult(chat_id=chat_id, success=False, error=str(exc))

    async def broadcast(
        self, chat_ids: list[str], text: str, parse_mode: str | None = "HTML"
    ) -> list[DeliveryResult]:
        """Send to every chat sequentially (telegram bots have a global rate limit)."""

        results: list[DeliveryResult] = []
        for cid in chat_ids:
            results.append(await self.send_message(cid, text, parse_mode=parse_mode))
        return results

    async def check(self) -> bool:
        """Hit ``getMe`` to verify the token."""

        if not self._bot:
            return False
        try:
            me = await self._bot.get_me()
            log.info("Telegram bot authorised as @{}", me.username)
            return True
        except Exception as exc:
            log.warning("telegram getMe failed: {}", exc)
            return False
