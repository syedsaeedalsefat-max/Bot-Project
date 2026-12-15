"""Non-blocking background data collection & vault pipeline with mutex lock and SHA-256 verification."""

from __future__ import annotations

import asyncio
import csv
import hashlib
import json
import logging
import random
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

from telegram import Bot
from telegram.error import TelegramError

logger = logging.getLogger(__name__)

CONFLICT_MESSAGE = "409 Conflict: Pipeline already running"


@dataclass(frozen=True)
class PipelineResult:
    report_path: Path
    total_records: int
    valid_records: int
    quarantined_count: int
    duration_seconds: float
    sha256_checksum: str


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file using chunked streaming."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _generate_healthcare_batch(batch_id: str, count: int = 24) -> list[dict[str, Any]]:
    """Generate a realistic batch of healthcare telemetry records (including malformed ones for quarantine)."""
    departments = ["Cardiology", "Emergency", "Outpatient", "ICU", "Pediatrics"]
    records: list[dict[str, Any]] = []
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for idx in range(1, count + 1):
        # Intentionally inject ~10-15% malformed records to exercise vault quarantine
        if idx in (5, 13, 21):
            records.append(
                {
                    "record_id": f"{batch_id}-REC-{idx:03d}",
                    "department": random.choice(departments),
                    "heart_rate_bpm": -1 if idx == 5 else 999,
                    "spo2_pct": 140 if idx == 13 else 12,
                    "systolic_bp": 0,
                    "diastolic_bp": 0,
                    "temp_c": 99.9,
                    "collected_at_utc": now_iso,
                    "corruption_reason": "out_of_bounds_sensor_reading",
                }
            )
        else:
            records.append(
                {
                    "record_id": f"{batch_id}-REC-{idx:03d}",
                    "department": random.choice(departments),
                    "heart_rate_bpm": random.randint(58, 104),
                    "spo2_pct": random.randint(95, 100),
                    "systolic_bp": random.randint(105, 138),
                    "diastolic_bp": random.randint(65, 88),
                    "temp_c": round(random.uniform(36.2, 37.6), 1),
                    "collected_at_utc": now_iso,
                }
            )
    return records


def _is_valid_record(rec: dict[str, Any]) -> tuple[bool, str]:
    """Validate healthcare vital-sign bounds."""
    try:
        hr = int(rec["heart_rate_bpm"])
        spo2 = int(rec["spo2_pct"])
        sys_bp = int(rec["systolic_bp"])
        dia_bp = int(rec["diastolic_bp"])
        temp = float(rec["temp_c"])
    except (KeyError, TypeError, ValueError):
        return False, "missing_or_non_numeric_fields"

    if not (30 <= hr <= 220):
        return False, f"invalid_heart_rate:{hr}"
    if not (50 <= spo2 <= 100):
        return False, f"invalid_spo2:{spo2}"
    if not (60 <= sys_bp <= 250) or not (35 <= dia_bp <= 150):
        return False, f"invalid_bp:{sys_bp}/{dia_bp}"
    if not (33.0 <= temp <= 43.0):
        return False, f"invalid_temp:{temp}"
    return True, "ok"


class PipelineManager:
    """Manages non-blocking background pipeline execution with a strict asyncio.Lock."""

    def __init__(
        self,
        vault_dir: Path,
        quarantine_dir: Path,
        report_dir: Path,
        stage_delay: float = 4.0,
    ) -> None:
        self.vault_dir = vault_dir
        self.quarantine_dir = quarantine_dir
        self.report_dir = report_dir
        self.stage_delay = stage_delay
        self._lock = asyncio.Lock()
        self._active_task: asyncio.Task[None] | None = None

    @property
    def is_running(self) -> bool:
        return self._lock.locked()

    @property
    def state(self) -> str:
        return "RUNNING" if self.is_running else "IDLE"

    async def start_pipeline(
        self,
        bot: Bot,
        chat_id: int,
        status_message_id: int,
    ) -> bool:
        """
        Attempt to acquire the execution lock and start the pipeline in the background.
        Returns False immediately if the pipeline is already running (409 Conflict).
        """
        if self._lock.locked():
            return False

        # Lock is currently unlocked, so acquire() completes immediately without yielding.
        await self._lock.acquire()
        self._active_task = asyncio.create_task(
            self._run_with_lock(bot=bot, chat_id=chat_id, status_message_id=status_message_id),
            name="healthcare-vault-pipeline",
        )
        return True

    async def _safe_edit_status(
        self,
        bot: Bot,
        chat_id: int,
        message_id: int,
        text: str,
    ) -> None:
        """Update the live progress message, swallowing transient Telegram API errors."""
        try:
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                parse_mode="Markdown",
            )
        except TelegramError as exc:
            logger.warning("Failed to update live progress message %s: %s", message_id, exc)

    async def run_pipeline_stages(
        self,
        on_stage: Callable[[str], Awaitable[None]] | None = None,
    ) -> PipelineResult:
        """Execute the 3-stage scraping, vault sorting, and CSV report generation workflow."""
        start_ts = time.perf_counter()
        batch_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self.quarantine_dir.mkdir(parents=True, exist_ok=True)
        self.report_dir.mkdir(parents=True, exist_ok=True)

        # Stage 1/3: Scraping
        if on_stage is not None:
            await on_stage("⏳ *Stage 1/3: Scraping* — Collecting healthcare telemetry...")
        await asyncio.sleep(self.stage_delay)
        raw_records = _generate_healthcare_batch(batch_id=batch_id, count=24)

        # Stage 2/3: Vault Sorting & Quarantine
        if on_stage is not None:
            await on_stage(
                "🗂️ *Stage 2/3: Vault Sorting* — Validating records & quarantining anomalies..."
            )
        await asyncio.sleep(self.stage_delay)

        valid_records: list[dict[str, Any]] = []
        quarantined_count = 0

        for rec in raw_records:
            ok, reason = _is_valid_record(rec)
            if ok:
                valid_records.append(rec)
            else:
                quarantined_count += 1
                q_file = self.quarantine_dir / f"{rec['record_id']}.quarantine.json"
                q_payload = {**rec, "quarantine_reason": reason}
                q_file.write_text(json.dumps(q_payload, indent=2), encoding="utf-8")

        vault_batch_file = self.vault_dir / f"vault_{batch_id}.json"
        vault_batch_file.write_text(json.dumps(valid_records, indent=2), encoding="utf-8")

        # Stage 3/3: Complete & CSV Export
        if on_stage is not None:
            await on_stage(
                "📦 *Stage 3/3: Complete* — Generating verified CSV report & SHA-256 checksum..."
            )
        await asyncio.sleep(self.stage_delay)

        report_path = self.report_dir / f"healthcare_vault_report_{batch_id}.csv"
        fieldnames = [
            "record_id",
            "department",
            "heart_rate_bpm",
            "spo2_pct",
            "systolic_bp",
            "diastolic_bp",
            "temp_c",
            "collected_at_utc",
        ]
        with report_path.open("w", newline="", encoding="utf-8") as csv_fh:
            writer = csv.DictWriter(csv_fh, fieldnames=fieldnames)
            writer.writeheader()
            for row in valid_records:
                writer.writerow({k: row[k] for k in fieldnames})

        checksum = compute_sha256(report_path)
        duration = round(time.perf_counter() - start_ts, 2)

        return PipelineResult(
            report_path=report_path,
            total_records=len(raw_records),
            valid_records=len(valid_records),
            quarantined_count=quarantined_count,
            duration_seconds=duration,
            sha256_checksum=checksum,
        )

    async def _run_with_lock(
        self,
        bot: Bot,
        chat_id: int,
        status_message_id: int,
    ) -> None:
        """Run pipeline stages, deliver CSV document, and always release the mutex lock."""
        try:
            result = await self.run_pipeline_stages(
                on_stage=lambda msg: self._safe_edit_status(bot, chat_id, status_message_id, msg)
            )

            await self._safe_edit_status(
                bot,
                chat_id,
                status_message_id,
                "✅ *Stage 3/3: Complete* — Verified CSV report generated and delivered below.",
            )

            caption = (
                "📄 *Verified Pipeline Report*\n\n"
                f"• *Total Record Count:* `{result.total_records}` "
                f"(`{result.valid_records}` vaulted)\n"
                f"• *Execution Duration:* `{result.duration_seconds}s`\n"
                f"• *Quarantined File Count:* `{result.quarantined_count}`\n"
                f"• *SHA-256 Checksum:*\n`{result.sha256_checksum}`"
            )

            with result.report_path.open("rb") as doc_fh:
                await bot.send_document(
                    chat_id=chat_id,
                    document=doc_fh,
                    filename=result.report_path.name,
                    caption=caption,
                    parse_mode="Markdown",
                )
        except Exception as exc:
            logger.exception("Background pipeline failed: %s", exc)
            await self._safe_edit_status(
                bot,
                chat_id,
                status_message_id,
                f"❌ *Pipeline Error:* `{type(exc).__name__}: {exc}`",
            )
        finally:
            if self._lock.locked():
                self._lock.release()
            self._active_task = None
