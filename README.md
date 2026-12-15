# Health-Care Bot

A Telegram bot for authorized admins to check server health and run background healthcare data jobs without freezing the bot.

## What It Does

- **Admin-Only Access:** Only Telegram user IDs listed in `WHITELISTED_ADMINS` can use the bot. Unauthorized attempts are blocked and logged.
- **Live System Status (`/sysinfo`):** Shows OS, Python version, memory/disk usage, and whether a job is `IDLE` or `RUNNING`.
- **Background Data Pipeline (`/run_pipeline`):** Validates records, quarantines invalid ones, and sends back a CSV report with a SHA-256 checksum while keeping the bot responsive.

## Quick Start

1. **Install dependencies**

   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate
   # macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure environment**

   Copy `.env.example` to `.env` and fill in the required values:

   ```env
   TELEGRAM_BOT_TOKEN=your_bot_token_from_botfather
   WHITELISTED_ADMINS=123456789
   ```

   *(See `.env.example` for optional folder paths and delay settings.)*

3. **Run the bot**

   ```bash
   python -m bot.bot_controller
   ```

## Commands

| Command | Description |
| --- | --- |
| `/start` | Opens the button menu |
| `/sysinfo` | Shows system stats and pipeline status |
| `/run_pipeline` | Runs the data pipeline and sends the CSV report |
| `/help` | Lists available commands |

## Tests

```bash
pytest -v
```
