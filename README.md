# Health-Care Ops Bot

RBAC-protected Telegram bot for live system monitoring (`/sysinfo`) and non-blocking background data pipeline execution (`/run_pipeline`) with verified CSV delivery.

**Prerequisite:** Python 3.11+ and Git installed on Windows.

---

## 1. Setup & Install

Open **PowerShell** or **Command Prompt** and run the commands for your shell.

### Option A: PowerShell

```powershell
git clone https://github.com/syedsaeedalsefat-max/Bot-Project.git
cd Bot-Project
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

*(If PowerShell blocks script activation, run `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned` once, then re-run `.\.venv\Scripts\Activate.ps1`.)*

### Option B: Command Prompt (`cmd`)

```bat
git clone https://github.com/syedsaeedalsefat-max/Bot-Project.git
cd Bot-Project
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
copy .env.example .env
```

---

## 2. Configure `.env`

Open `.env` from the terminal:

```bat
notepad .env
```

Set your Telegram Bot Token (provided by your administrator or your own Telegram bot) and the authorized numeric Telegram User ID(s), then save:

```env
TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here
WHITELISTED_ADMINS=123456789
```

> Never commit `.env` or real tokens to Git. `.gitignore` already excludes `.env`.

### Environment Variables

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | Yes | — | Telegram Bot API token |
| `WHITELISTED_ADMINS` | Yes | — | Comma-separated numeric Telegram User IDs allowed to access the bot |
| `AUDIT_LOG_PATH` | No | `logs/security_audit.log` | Unauthorized access log file |
| `VAULT_DIR` | No | `data/vault` | Validated records output folder |
| `QUARANTINE_DIR` | No | `data/quarantine` | Invalid records output folder |
| `REPORT_DIR` | No | `data/reports` | Generated CSV reports folder |
| `PIPELINE_STAGE_DELAY` | No | `4` | Seconds per pipeline stage |
| `LOG_LEVEL` | No | `INFO` | Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |

---

## 3. Run the Bot

With `(.venv)` active in PowerShell or Command Prompt:

```bat
python -m bot.bot_controller
```

Press `Ctrl+C` in the terminal to stop the bot.

---

## 4. Bot Commands

| Command | Description |
| --- | --- |
| `/start` | Verifies admin access and opens the button menu |
| `/sysinfo` | Shows OS, architecture, Python version, RAM/disk usage, and pipeline state (`IDLE` / `RUNNING`) |
| `/run_pipeline` | Runs the 3-stage pipeline in the background and sends the CSV report with SHA-256 checksum |
| `/help` | Lists available commands |

---

## 5. Run Tests

```bat
pytest -v
```
