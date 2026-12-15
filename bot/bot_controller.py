"""Event-driven, RBAC-protected Telegram Bot controller."""

from __future__ import annotations

import logging
import sys

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import NetworkError, RetryAfter, TelegramError, TimedOut
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from bot.auth import SecurityAuditLogger, require_admin
from bot.config import Settings
from bot.pipeline import CONFLICT_MESSAGE, PipelineManager
from bot.sysinfo import collect_sysinfo, format_sysinfo_message

logger = logging.getLogger(__name__)


def build_main_menu_keyboard() -> InlineKeyboardMarkup:
    """Build interactive inline keyboard menu for core bot operations."""
    keyboard = [
        [
            InlineKeyboardButton("🖥️ System Health (/sysinfo)", callback_data="action:sysinfo"),
            InlineKeyboardButton("🚀 Run Pipeline (/run_pipeline)", callback_data="action:run_pipeline"),
        ],
        [
            InlineKeyboardButton("❓ Command Help", callback_data="action:help"),
        ],
    ]
    return InlineKeyboardMarkup(keyboard)


def _get_pipeline_manager(context: ContextTypes.DEFAULT_TYPE) -> PipelineManager:
    return context.bot_data["pipeline_manager"]


@require_admin
async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Verify admin authorization and display the interactive inline keyboard menu."""
    user = update.effective_user
    display_name = user.first_name if user and user.first_name else "Admin"
    text = (
        f"✅ *Authorized Session Verified*\n"
        f"Welcome, *{display_name}* (`{user.id if user else 'unknown'}`).\n\n"
        "Select an operation from the control panel below or use commands directly:\n"
        "• `/sysinfo` — Real-time host & pipeline telemetry\n"
        "• `/run_pipeline` — Trigger background collection & vault workflow\n"
        "• `/help` — Show available commands"
    )
    if update.effective_message is not None:
        await update.effective_message.reply_text(
            text,
            parse_mode="Markdown",
            reply_markup=build_main_menu_keyboard(),
        )


@require_admin
async def help_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show available admin commands."""
    text = (
        "📖 *Operations Bot Commands*\n\n"
        "• `/start` — Verify authorization & open control menu\n"
        "• `/sysinfo` — Real-time OS, CPU arch, Python, RAM/Disk & pipeline state\n"
        "• `/run_pipeline` — Run non-blocking background scraping, vault sorting & CSV delivery\n"
        "• `/help` — Display this help message"
    )
    if update.effective_message is not None:
        await update.effective_message.reply_text(text, parse_mode="Markdown")


async def _send_sysinfo(message_target: object, pipeline_manager: PipelineManager) -> None:
    """Collect and send host telemetry to the target Telegram message."""
    telemetry = collect_sysinfo(pipeline_state=pipeline_manager.state)
    await message_target.reply_text(format_sysinfo_message(telemetry), parse_mode="Markdown")


async def _trigger_pipeline(
    message_target: object,
    bot: object,
    chat_id: int,
    pipeline_manager: PipelineManager,
) -> None:
    """Trigger the background pipeline or reply with 409 Conflict if already running."""
    if pipeline_manager.is_running:
        await message_target.reply_text(CONFLICT_MESSAGE)
        return

    status_msg = await message_target.reply_text(
        "🚀 *Pipeline Accepted* — Initializing background workflow...",
        parse_mode="Markdown",
    )
    started = await pipeline_manager.start_pipeline(
        bot=bot,
        chat_id=chat_id,
        status_message_id=status_msg.message_id,
    )
    if not started:
        await status_msg.edit_text(CONFLICT_MESSAGE)


@require_admin
async def sysinfo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Immediately report real-time host telemetry and current pipeline state."""
    if update.effective_message is None:
        return
    await _send_sysinfo(update.effective_message, _get_pipeline_manager(context))


@require_admin
async def run_pipeline_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Trigger the background pipeline non-blockingly or return 409 Conflict if busy."""
    if update.effective_message is None or update.effective_chat is None:
        return
    await _trigger_pipeline(
        message_target=update.effective_message,
        bot=context.bot,
        chat_id=update.effective_chat.id,
        pipeline_manager=_get_pipeline_manager(context),
    )


@require_admin
async def menu_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle inline keyboard callbacks with strict RBAC enforcement."""
    query = update.callback_query
    if query is None:
        return

    await query.answer()
    action = query.data or ""
    if query.message is None:
        return

    if action == "action:sysinfo":
        await _send_sysinfo(query.message, _get_pipeline_manager(context))
    elif action == "action:run_pipeline":
        if update.effective_chat is None:
            return
        await _trigger_pipeline(
            message_target=query.message,
            bot=context.bot,
            chat_id=update.effective_chat.id,
            pipeline_manager=_get_pipeline_manager(context),
        )
    elif action == "action:help":
        await query.message.reply_text(
            "📖 *Operations Bot Commands*\n\n"
            "• `/start` — Control menu\n"
            "• `/sysinfo` — System health & pipeline state\n"
            "• `/run_pipeline` — Background data collection & CSV report\n"
            "• `/help` — Command reference",
            parse_mode="Markdown",
        )
    else:
        await query.message.reply_text(f"⚠️ Unknown action: `{action}`", parse_mode="Markdown")


@require_admin
async def unknown_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Gracefully handle unrecognized commands from authorized users."""
    if update.effective_message is not None:
        await update.effective_message.reply_text(
            "⚠️ Unknown command. Use `/start` or `/help` to view available operations.",
            parse_mode="Markdown",
        )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Global error handler for Telegram API timeouts, network errors, and unexpected exceptions."""
    err = context.error
    if isinstance(err, TimedOut):
        logger.warning("Telegram API request timed out: %s", err)
        return
    if isinstance(err, RetryAfter):
        logger.warning("Telegram API rate-limited; retry after %ss: %s", err.retry_after, err)
        return
    if isinstance(err, NetworkError):
        logger.warning("Telegram network error (transient): %s", err)
        return
    if isinstance(err, TelegramError):
        logger.error("Telegram API error: %s", err)
        return

    logger.exception("Unhandled exception while processing update %r", update, exc_info=err)


def build_application(settings: Settings) -> Application:
    """Construct and wire the python-telegram-bot Application with RBAC and handlers."""
    app = (
        Application.builder()
        .token(settings.telegram_bot_token)
        .connect_timeout(15.0)
        .read_timeout(30.0)
        .write_timeout(30.0)
        .build()
    )

    app.bot_data["whitelisted_admins"] = settings.whitelisted_admins
    app.bot_data["audit_logger"] = SecurityAuditLogger(settings.audit_log_path)
    app.bot_data["pipeline_manager"] = PipelineManager(
        vault_dir=settings.vault_dir,
        quarantine_dir=settings.quarantine_dir,
        report_dir=settings.report_dir,
        stage_delay=settings.pipeline_stage_delay,
    )

    app.add_handler(CommandHandler("start", start_handler))
    app.add_handler(CommandHandler("help", help_handler))
    app.add_handler(CommandHandler("sysinfo", sysinfo_handler))
    app.add_handler(CommandHandler("run_pipeline", run_pipeline_handler))
    app.add_handler(CallbackQueryHandler(menu_callback_handler))
    app.add_handler(MessageHandler(filters.COMMAND, unknown_command_handler))
    app.add_error_handler(error_handler)

    return app


def main() -> int:
    """Entry point for running the Telegram Bot controller."""
    settings = Settings.from_env()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    errors = settings.validate()
    if errors:
        for err in errors:
            logger.error("Configuration error: %s", err)
        logger.error(
            "Bot startup aborted cleanly. Copy .env.example to .env and set TELEGRAM_BOT_TOKEN and WHITELISTED_ADMINS."
        )
        return 1

    logger.info(
        "Starting RBAC-protected Bot Controller (%d whitelisted admin(s))...",
        len(settings.whitelisted_admins),
    )
    app = build_application(settings)
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
