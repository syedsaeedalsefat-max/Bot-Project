# Health-Care-Bot — RBAC-Protected Operations & Data Vault Telegram Bot

An event-driven, non-blocking Telegram Bot microservice built with `python-telegram-bot` (v22+ async) that enables whitelisted administrators to monitor real-time host telemetry, trigger background healthcare data collection and vault-sorting pipelines without blocking the bot, and receive verified CSV reports with SHA-256 integrity receipts.

## Features

- **Strict RBAC Gatekeeper (`bot/auth.py`):** Reusable `@require_admin` decorator validates every command and inline callback button against `WHITELISTED_ADMINS`. Unauthorized users receive `403 Forbidden: Access Denied`.
- **Security Audit Logging:** Every unauthorized attempt is logged with `user_id`, `username`, `attempted_command`, and ISO-8601 UTC timestamp to `logs/security_audit.log`.
- **Real-Time Host Telemetry (`/sysinfo`):** Reports OS identifier, platform architecture, Python version, RAM/Disk usage, and live pipeline state (`IDLE` or `RUNNING`) immediately—even while a pipeline is executing.
- **Non-Blocking Background Pipeline (`/run_pipeline`):**
  - Uses `asyncio.Lock` to enforce single-run mutual exclusion (`409 Conflict: Pipeline already running` on concurrent triggers).
  - Live progress updates on a single Telegram message via `edit_message_text` (`Stage 1/3: Scraping` → `Stage 2/3: Vault Sorting` → `Stage 3/3: Complete`).
  - Automatically delivers the final CSV report via `send_document` with a receipt containing total record count, execution duration, quarantined file count, and SHA-256 checksum.
- **Graceful Error Handling:** Handles unknown commands, Telegram API timeouts/rate limits, and missing environment variables without crashing.

---

## Project Structure

```text
Health-Care-Bot/
├── bot/
│   ├── __init__.py
│   ├── auth.py             # @require_admin RBAC gatekeeper & SecurityAuditLogger
│   ├── bot_controller.py   # Event-driven Telegram bot, handlers & error handling
│   ├── config.py           # .env loader & validation
│   ├── pipeline.py         # Non-blocking 3-stage pipeline, mutex lock & SHA-256
│   └── sysinfo.py          # Real-time host telemetry collector
├── tests/
│   └── test_bot_controller.py
├── .env.example
├── .gitignore
├── pyproject.toml
└── requirements.txt
```

---

## Setup & Installation

### 1. Create a Virtual Environment & Install Dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Copy `.env.example` to `.env` (never commit `.env` to Git):

```bash
cp .env.example .env
```

Edit `.env` with your credentials:

| Variable | Required | Description |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | Yes | Bot token from `@BotFather` |
| `WHITELISTED_ADMINS` | Yes | Comma-separated numeric Telegram User IDs (get yours from `@userinfobot`) |
| `AUDIT_LOG_PATH` | No | Path for unauthorized access logs (default: `logs/security_audit.log`) |
| `VAULT_DIR` | No | Validated records directory (default: `data/vault`) |
| `QUARANTINE_DIR` | No | Quarantined malformed records directory (default: `data/quarantine`) |
| `REPORT_DIR` | No | Generated CSV reports directory (default: `data/reports`) |
| `PIPELINE_STAGE_DELAY` | No | Seconds per pipeline stage (default: `4`) |
| `LOG_LEVEL` | No | Logging level: `DEBUG`, `INFO`, `WARNING`, `ERROR` (default: `INFO`) |

### 3. Run the Bot

```bash
python -m bot.bot_controller
```

---

## Commands

| Command | Access | Description |
| --- | --- | --- |
| `/start` | Admin only | Verifies authorization and displays the interactive inline keyboard menu |
| `/sysinfo` | Admin only | Reports OS, architecture, Python version, memory/disk usage, and pipeline state (`IDLE` / `RUNNING`) |
| `/run_pipeline` | Admin only | Triggers the non-blocking 3-stage scraping, vault sorting, and CSV report delivery workflow |
| `/help` | Admin only | Displays available commands |

---

## Running Tests

```bash
pytest -v
```
