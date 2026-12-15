"""Environment configuration loader with graceful validation."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

logger = logging.getLogger(__name__)


def _parse_admin_ids(raw: str) -> frozenset[int]:
    """Parse comma-separated Telegram user IDs, skipping invalid entries safely."""
    admin_ids: set[int] = set()
    for item in raw.split(","):
        cleaned = item.strip()
        if not cleaned:
            continue
        try:
            admin_ids.add(int(cleaned))
        except ValueError:
            logger.warning(
                "Ignoring invalid WHITELISTED_ADMINS entry %r (must be numeric Telegram User ID).",
                cleaned,
            )
    return frozenset(admin_ids)


def _parse_float(raw: str | None, default: float) -> float:
    if not raw:
        return default
    try:
        val = float(raw.strip())
        return max(0.0, val)
    except ValueError:
        logger.warning("Ignoring invalid float env value %r; using default %s.", raw, default)
        return default


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    whitelisted_admins: frozenset[int]
    audit_log_path: Path
    vault_dir: Path
    quarantine_dir: Path
    report_dir: Path
    pipeline_stage_delay: float
    log_level: str

    @classmethod
    def from_env(cls, env_file: str | Path | None = None) -> Settings:
        """Load settings from environment variables and optional .env file."""
        if env_file is not None:
            load_dotenv(dotenv_path=env_file, override=False)
        else:
            load_dotenv(override=False)

        token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        admins_raw = os.getenv("WHITELISTED_ADMINS", "")
        whitelisted_admins = _parse_admin_ids(admins_raw)

        return cls(
            telegram_bot_token=token,
            whitelisted_admins=whitelisted_admins,
            audit_log_path=Path(os.getenv("AUDIT_LOG_PATH", "logs/security_audit.log")),
            vault_dir=Path(os.getenv("VAULT_DIR", "data/vault")),
            quarantine_dir=Path(os.getenv("QUARANTINE_DIR", "data/quarantine")),
            report_dir=Path(os.getenv("REPORT_DIR", "data/reports")),
            pipeline_stage_delay=_parse_float(os.getenv("PIPELINE_STAGE_DELAY"), 4.0),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO",
        )

    def validate(self) -> list[str]:
        """Return a list of configuration errors/warnings."""
        errors: list[str] = []
        if not self.telegram_bot_token or self.telegram_bot_token == "your_telegram_bot_token_here":
            errors.append("Missing or placeholder TELEGRAM_BOT_TOKEN in environment / .env.")
        if not self.whitelisted_admins:
            logger.warning(
                "WHITELISTED_ADMINS is empty or unset. All incoming commands will be denied (fail-closed)."
            )
        return errors
