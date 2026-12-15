# Health-Care Ops Bot (Telegram RBAC & Pipeline Controller)

A beginner-friendly, **role-based access controlled (RBAC)** Telegram bot built with Python. Authorized admins can check live server health and trigger a non-blocking healthcare data validation pipeline directly from Telegram—complete with quarantined invalid records, a verified CSV report (with SHA-256 checksum), and security audit logging.

---

## Table of Contents

- [Features](#features)
- [Prerequisites](#prerequisites)
- [Quick Start (Copy & Paste in VS Code Terminal)](#quick-start-copy--paste-in-vs-code-terminal)
  - [1. Clone & Open the Project](#1-clone--open-the-project)
  - [2. Create a Virtual Environment & Install Packages](#2-create-a-virtual-environment--install-packages)
  - [3. Get Your Telegram Bot Token & User ID](#3-get-your-telegram-bot-token--user-id)
  - [4. Create Your `.env` Configuration File](#4-create-your-env-configuration-file)
  - [5. Start the Bot](#5-start-the-bot)
- [Play With the Bot on Telegram](#play-with-the-bot-on-telegram)
- [Run the Automated Tests](#run-the-automated-tests)
- [Configuration Reference (`.env`)](#configuration-reference-env)
- [Project Structure](#project-structure)
- [Troubleshooting](#troubleshooting)

---

## Features

- **Strict Admin-Only Access (Fail-Closed RBAC):** Only Telegram numeric User IDs listed in `WHITELISTED_ADMINS` can use commands or menu buttons. Anyone else receives `403 Forbidden: Access Denied`, and the attempt is recorded in `logs/security_audit.log`.
- **Live System Telemetry (`/sysinfo`):** Reports OS, CPU architecture, Python version, RAM usage, disk usage, and whether the background pipeline is `IDLE` or `RUNNING`.
- **Non-Blocking Background Pipeline (`/run_pipeline`):**
  - Generates a sample batch of 24 healthcare vital-sign records (intentionally including malformed readings to test validation).
  - Separates valid records into `data/vault/` and invalid records into `data/quarantine/`.
  - Builds a CSV report in `data/reports/`, computes its **SHA-256 checksum**, and sends the file to your Telegram chat.
  - Keeps `/sysinfo` and `/help` responsive while running, and blocks duplicate concurrent runs with `409 Conflict: Pipeline already running`.
- **Interactive Button Menu (`/start`):** Displays clickable inline buttons for System Health, Run Pipeline, and Command Help.

---

## Prerequisites

- **Python 3.11 or newer** ([Download Python](https://www.python.org/downloads/))
- **VS Code** (with the terminal opened via **Terminal → New Terminal** or `` Ctrl+` ``)
- **A Telegram account** (mobile or desktop)

---

## Quick Start (Copy & Paste in VS Code Terminal)

> **Tip:** In VS Code, open the integrated terminal with `` Ctrl+` `` (or **Terminal → New Terminal**), then copy and paste the commands for your operating system.

### 1. Clone & Open the Project

If you haven't downloaded the repository yet:

```bash
git clone https://github.com/syedsaeedalsefat-max/Bot-Project.git
cd Bot-Project
code .
```

*(If you already have the folder open in VS Code, skip this step.)*

---

### 2. Create a Virtual Environment & Install Packages

Choose the block that matches your VS Code terminal:

#### Windows — PowerShell *(VS Code default)*

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

> **If PowerShell says "running scripts is disabled on this system"**, run this once, then retry `.\.venv\Scripts\Activate.ps1`:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
> ```

#### Windows — Command Prompt (`cmd`)

```bat
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
```

#### macOS / Linux (`bash` / `zsh`)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

You should see `(.venv)` at the beginning of your terminal prompt.

---

### 3. Get Your Telegram Bot Token & User ID

1. **Create a Bot Token:**
   - Open Telegram and search for **`@BotFather`**.
   - Send `/newbot`, choose a name and a username (ending in `bot`).
   - Copy the **HTTP API token** `@BotFather` gives you (looks like `123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ`).
2. **Find Your Numeric Telegram User ID:**
   - Search for **`@userinfobot`** on Telegram and send `/start`.
   - Copy the numeric **Id** (for example, `123456789`).

---

### 4. Create Your `.env` Configuration File

Copy `.env.example` to `.env`:

**Windows (PowerShell):**

```powershell
Copy-Item .env.example .env
```

**Windows (`cmd`):**

```bat
copy .env.example .env
```

**macOS / Linux:**

```bash
cp .env.example .env
```

Now open `.env` in VS Code (`code .env`) and replace the two required values with your own token and user ID:

```env
TELEGRAM_BOT_TOKEN=123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ
WHITELISTED_ADMINS=123456789
```

> **Note:** To allow multiple admins, separate their numeric IDs with commas:
> `WHITELISTED_ADMINS=123456789,987654321`

---

### 5. Start the Bot

Run the bot from the project root (with `(.venv)` active):

```bash
python -m bot.bot_controller
```

When it connects successfully, you will see logs like:

```text
Starting RBAC-protected Bot Controller (1 whitelisted admin(s))...
```

Keep this terminal running while using the bot. Press `Ctrl+C` in the terminal to stop it.

---

## Play With the Bot on Telegram

Open your new bot in Telegram and try these commands:

| Command | What It Does |
| --- | --- |
| `/start` | Verifies your admin ID and opens the interactive button menu |
| `/sysinfo` | Displays live OS, architecture, Python version, RAM/disk usage, and pipeline state (`IDLE` or `RUNNING`) |
| `/run_pipeline` | Runs the 3-stage background pipeline (~12 seconds by default), edits live progress messages, and sends back a CSV report + SHA-256 checksum |
| `/help` | Lists all available bot commands |

### Things to Try

1. Send `/start` and click **System Health (`/sysinfo`)** or **Run Pipeline (`/run_pipeline`)**.
2. While the pipeline is running, send `/sysinfo`—notice the bot stays responsive and shows `RUNNING`.
3. Try sending `/run_pipeline` a second time before the first run finishes—you will get `409 Conflict: Pipeline already running`.
4. Check the generated files in your workspace under `data/vault/`, `data/quarantine/`, and `data/reports/`.
5. Have a non-whitelisted Telegram account message the bot—it will receive `403 Forbidden: Access Denied` and log an entry in `logs/security_audit.log`.

---

## Run the Automated Tests

The test suite runs offline (no real Telegram token required). With `(.venv)` activated, paste:

```bash
pytest -v
```

---

## Configuration Reference (`.env`)

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | **Yes** | — | Bot token from `@BotFather` |
| `WHITELISTED_ADMINS` | **Yes** | *(empty)* | Comma-separated numeric Telegram user IDs allowed to use the bot |
| `AUDIT_LOG_PATH` | No | `logs/security_audit.log` | Path for JSON-lines unauthorized access audit logs |
| `VAULT_DIR` | No | `data/vault` | Directory for validated batch JSON files |
| `QUARANTINE_DIR` | No | `data/quarantine` | Directory for invalid/malformed records |
| `REPORT_DIR` | No | `data/reports` | Directory for generated CSV reports |
| `PIPELINE_STAGE_DELAY` | No | `4` | Seconds per pipeline stage (3 stages = ~12s total; set to `1` for faster testing) |
| `LOG_LEVEL` | No | `INFO` | Logging verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |

---

## Project Structure

```text
├── bot/
│   ├── __init__.py
│   ├── auth.py             # @require_admin RBAC decorator & SecurityAuditLogger
│   ├── bot_controller.py   # Telegram handlers, inline menu, error handling, entry point
│   ├── config.py           # .env loader and configuration validation
│   ├── pipeline.py         # Non-blocking 3-stage pipeline, quarantine logic & SHA-256 CSV report
│   └── sysinfo.py          # Host CPU/OS/memory/disk telemetry via psutil
├── tests/
│   └── test_bot_controller.py
├── .env.example            # Template environment file
├── pyproject.toml          # Project metadata & pytest configuration
├── requirements.txt        # Python dependencies
└── README.md
```

---

## Troubleshooting

- **`Configuration error: Missing or placeholder TELEGRAM_BOT_TOKEN`**
  Make sure you created `.env` (not just `.env.example`) and pasted a valid token from `@BotFather`.
- **`403 Forbidden: Access Denied` for your own account**
  Verify `WHITELISTED_ADMINS` in `.env` contains your exact **numeric** Telegram User ID from `@userinfobot` (not your `@username`).
- **`python` is not recognized (Windows / macOS)**
  Try `py` on Windows (`py -m venv .venv`) or `python3` on macOS/Linux (`python3 -m venv .venv`).
- **Running without activating `.venv` on Windows**
  You can also run commands directly using the virtual environment's Python executable:
  ```powershell
  .\.venv\Scripts\python.exe -m bot.bot_controller
  ```
