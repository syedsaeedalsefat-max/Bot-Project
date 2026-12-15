"""Automated tests for RBAC, security audit logging, sysinfo, non-blocking pipeline, and error handling."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from telegram.error import TimedOut

from bot.auth import FORBIDDEN_MESSAGE, SecurityAuditLogger
from bot.bot_controller import (
    error_handler,
    main,
    menu_callback_handler,
    run_pipeline_handler,
    start_handler,
    sysinfo_handler,
    unknown_command_handler,
)
from bot.config import Settings
from bot.pipeline import CONFLICT_MESSAGE, PipelineManager, compute_sha256


def _make_context(
    whitelisted_admins: frozenset[int],
    audit_log_path: Path,
    tmp_path: Path,
    stage_delay: float = 0.05,
) -> SimpleNamespace:
    bot = MagicMock()
    bot.edit_message_text = AsyncMock()
    bot.send_document = AsyncMock()

    pipeline_manager = PipelineManager(
        vault_dir=tmp_path / "vault",
        quarantine_dir=tmp_path / "quarantine",
        report_dir=tmp_path / "reports",
        stage_delay=stage_delay,
    )
    bot_data = {
        "whitelisted_admins": whitelisted_admins,
        "audit_logger": SecurityAuditLogger(audit_log_path),
        "pipeline_manager": pipeline_manager,
    }
    return SimpleNamespace(bot=bot, bot_data=bot_data, error=None)


def _make_message_update(user_id: int, username: str, text: str, chat_id: int = 999) -> SimpleNamespace:
    status_msg = MagicMock()
    status_msg.message_id = 4242
    status_msg.edit_text = AsyncMock()

    message = MagicMock()
    message.text = text
    message.reply_text = AsyncMock(return_value=status_msg)

    user = SimpleNamespace(id=user_id, username=username, first_name=username)
    chat = SimpleNamespace(id=chat_id)
    return SimpleNamespace(
        effective_user=user,
        effective_message=message,
        effective_chat=chat,
        callback_query=None,
    )


def _make_callback_update(user_id: int, username: str, data: str, chat_id: int = 999) -> SimpleNamespace:
    message = MagicMock()
    message.reply_text = AsyncMock()

    query = MagicMock()
    query.data = data
    query.answer = AsyncMock()
    query.message = message

    user = SimpleNamespace(id=user_id, username=username, first_name=username)
    chat = SimpleNamespace(id=chat_id)
    return SimpleNamespace(
        effective_user=user,
        effective_message=None,
        effective_chat=chat,
        callback_query=query,
    )


async def test_rbac_denies_unauthorized_command_and_logs_audit(tmp_path: Path) -> None:
    audit_path = tmp_path / "logs" / "security_audit.log"
    context = _make_context(frozenset({1001}), audit_path, tmp_path)
    update = _make_message_update(user_id=9999, username="intruder", text="/sysinfo")

    await sysinfo_handler(update, context)

    update.effective_message.reply_text.assert_awaited_once_with(FORBIDDEN_MESSAGE)
    assert audit_path.exists()
    lines = audit_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["user_id"] == 9999
    assert entry["username"] == "intruder"
    assert entry["attempted_command"] == "/sysinfo"
    assert entry["timestamp_utc"].endswith("Z")


async def test_rbac_denies_unauthorized_callback_button(tmp_path: Path) -> None:
    audit_path = tmp_path / "logs" / "security_audit.log"
    context = _make_context(frozenset({1001}), audit_path, tmp_path)
    update = _make_callback_update(user_id=8888, username="bad_actor", data="action:run_pipeline")

    await menu_callback_handler(update, context)

    update.callback_query.answer.assert_awaited_once_with(FORBIDDEN_MESSAGE, show_alert=True)
    entry = json.loads(audit_path.read_text(encoding="utf-8").strip())
    assert entry["user_id"] == 8888
    assert entry["attempted_command"] == "callback:action:run_pipeline"


async def test_authorized_start_and_unknown_command(tmp_path: Path) -> None:
    audit_path = tmp_path / "logs" / "security_audit.log"
    context = _make_context(frozenset({1001}), audit_path, tmp_path)

    start_update = _make_message_update(user_id=1001, username="admin1", text="/start")
    await start_handler(start_update, context)

    start_update.effective_message.reply_text.assert_awaited_once()
    kwargs = start_update.effective_message.reply_text.call_args.kwargs
    assert "reply_markup" in kwargs
    assert not audit_path.exists()

    unknown_update = _make_message_update(user_id=1001, username="admin1", text="/doesnotexist")
    await unknown_command_handler(unknown_update, context)
    assert "Unknown command" in unknown_update.effective_message.reply_text.call_args.args[0]


async def test_non_blocking_pipeline_lock_sysinfo_and_csv_delivery(tmp_path: Path) -> None:
    audit_path = tmp_path / "logs" / "security_audit.log"
    context = _make_context(frozenset({1001}), audit_path, tmp_path, stage_delay=0.15)
    pm: PipelineManager = context.bot_data["pipeline_manager"]

    # 1. Start pipeline (returns immediately without blocking)
    run_update_1 = _make_message_update(user_id=1001, username="admin1", text="/run_pipeline")
    await run_pipeline_handler(run_update_1, context)
    assert pm.is_running is True
    assert pm.state == "RUNNING"

    # 2. Calling /sysinfo while pipeline is running responds immediately with RUNNING
    sysinfo_update = _make_message_update(user_id=1001, username="admin1", text="/sysinfo")
    await sysinfo_handler(sysinfo_update, context)
    sysinfo_text = sysinfo_update.effective_message.reply_text.call_args.args[0]
    assert "RUNNING" in sysinfo_text
    assert "Python:" in sysinfo_text

    # 3. Duplicate /run_pipeline is rejected immediately with 409 Conflict
    run_update_2 = _make_message_update(user_id=1001, username="admin1", text="/run_pipeline")
    await run_pipeline_handler(run_update_2, context)
    run_update_2.effective_message.reply_text.assert_awaited_once_with(CONFLICT_MESSAGE)

    # 4. Wait for background pipeline task to finish
    assert pm._active_task is not None
    await pm._active_task

    assert pm.is_running is False
    assert pm.state == "IDLE"

    # Verify live progress stages were edited on the single status message
    edited_texts = [call.kwargs["text"] for call in context.bot.edit_message_text.call_args_list]
    assert any("Stage 1/3" in t for t in edited_texts)
    assert any("Stage 2/3" in t for t in edited_texts)
    assert any("Stage 3/3" in t for t in edited_texts)

    # Verify CSV document delivery + SHA-256 receipt
    context.bot.send_document.assert_awaited_once()
    send_kwargs = context.bot.send_document.call_args.kwargs
    caption = send_kwargs["caption"]
    report_files = list((tmp_path / "reports").glob("*.csv"))
    assert len(report_files) == 1
    expected_sha256 = compute_sha256(report_files[0])

    assert "Total Record Count:" in caption
    assert "Execution Duration:" in caption
    assert "Quarantined File Count:" in caption
    assert expected_sha256 in caption

    # Verify quarantined files were created
    quarantined_files = list((tmp_path / "quarantine").glob("*.quarantine.json"))
    assert len(quarantined_files) == 3


async def test_graceful_missing_env_and_timeout_error_handler(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
    monkeypatch.setenv("WHITELISTED_ADMINS", "not_a_number, 12345")
    settings = Settings.from_env()
    assert settings.whitelisted_admins == frozenset({12345})
    assert len(settings.validate()) == 1
    assert main() == 1

    # Timeout error handler should not raise
    ctx = SimpleNamespace(error=TimedOut("Request timed out"))
    await error_handler(None, ctx)
