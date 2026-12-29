"""All settings in one place. Secrets come only from environment variables."""
import os

from dotenv import load_dotenv

load_dotenv()  # reads .env on a laptop. On the server the variables are already set.

# Secrets: never write these in the code or in GitHub.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
ALUMNX_MCP_URL = os.getenv("ALUMNX_MCP_URL", "").strip()
DASHBOARD_PASSWORD = os.getenv("DASHBOARD_PASSWORD", "").strip()  # optional

# Postgres on the server, a small local file on a laptop.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///alumnx_assistant.db").strip()

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()

# US dollars per 1 million tokens: (input, output). Checked 29 December 2026.
PRICES = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-3.8-flash": (1.50, 7.50),
}

# Limits that stop one visitor from using up the credits.
MAX_MESSAGE_CHARS = 1500
MAX_RESUME_BYTES = 5 * 1024 * 1024
MESSAGES_PER_MINUTE = 15
DAILY_BUDGET_USD = float(os.getenv("DAILY_BUDGET_USD", "1.00"))

CONTACT = "support@alumnx.com or WhatsApp +91 99490 14298"
