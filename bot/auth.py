"""Reusable Role-Based Access Control (RBAC) gatekeeper and security audit logger."""

from __future__ import annotations

import functools
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Iterable

from telegram import Update
from telegram.error import TelegramError
from telegram.ext import ContextTypes

logger = logging.getLogger(__name__)

FORBIDDEN_MESSAGE = "403 Forbidden: Access Denied"


class SecurityAuditLogger:
    """Appends unauthorized access attempts to a persistent security audit log."""

    def __init__(self, log_path: Path) -> None:
        self.log_path = log_path

    def log_unauthorized(
        self,
        user_id: int | None,
        username: str | None,
        attempted_command: str,
        timestamp_utc: datetime | None = None,
    ) -> dict[str, Any]:
        """Record an unauthorized access attempt with UTC timestamp."""
        ts = timestamp_utc or datetime.now(timezone.utc)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        ts_iso = ts.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        entry: dict[str, Any] = {
            "timestamp_utc": ts_iso,
            "event": "UNAUTHORIZED_ACCESS",
            "user_id": user_id,
            "username": username or "N/A",
            "attempted_command": attempted_command,
        }

        logger.warning(
            "SECURITY_AUDIT | %s | user_id=%s | username=%s | command=%s",
            ts_iso,
            user_id,
            entry["username"],
            attempted_command,
        )

        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError as exc:
            logger.error("Failed to write security audit log to %s: %s", self.log_path, exc)

        return entry


def is_authorized(user_id: int | None, whitelisted_admins: Iterable[int]) -> bool:
    """Return True iff user_id is present in whitelisted_admins."""
    if user_id is None:
        return False
    return user_id in whitelisted_admins


def extract_attempted_action(update: Update) -> str:
    """Extract the attempted command or callback action from a Telegram Update."""
    if update.callback_query is not None:
        data = update.callback_query.data or ""
        return f"callback:{data}" if data else "callback:<empty>"

    msg = update.effective_message
    if msg is not None and msg.text:
        return msg.text.strip().split()[0]

    return "<unknown_action>"


HandlerFunc = Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[Any]]


def require_admin(func: HandlerFunc) -> HandlerFunc:
    """Decorator enforcing strict RBAC against WHITELISTED_ADMINS on any handler."""

    @functools.wraps(func)
    async def wrapper(
        update: Update, context: ContextTypes.DEFAULT_TYPE, *args: Any, **kwargs: Any
    ) -> Any:
        user = update.effective_user
        user_id = user.id if user is not None else None
        username = user.username if user is not None else None

        bot_data = getattr(context, "bot_data", None) or {}
        whitelisted_admins: Iterable[int] = bot_data.get("whitelisted_admins", frozenset())
        audit_logger: SecurityAuditLogger | None = bot_data.get("audit_logger")

        if not is_authorized(user_id, whitelisted_admins):
            attempted = extract_attempted_action(update)
            if audit_logger is not None:
                audit_logger.log_unauthorized(
                    user_id=user_id,
                    username=username,
                    attempted_command=attempted,
                )
            else:
                logger.warning(
                    "SECURITY_AUDIT | unauthorized access | user_id=%s | username=%s | command=%s",
                    user_id,
                    username or "N/A",
                    attempted,
                )

            try:
                if update.callback_query is not None:
                    await update.callback_query.answer(FORBIDDEN_MESSAGE, show_alert=True)
                if update.effective_message is not None:
                    await update.effective_message.reply_text(FORBIDDEN_MESSAGE)
            except TelegramError as exc:
                logger.warning("Failed to send 403 Forbidden reply: %s", exc)
            return None

        return await func(update, context, *args, **kwargs)

    return wrapper
