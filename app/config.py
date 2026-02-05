"""
Configuration module for ModaMaker.

Loads settings from environment variables with sensible defaults.
All sensitive values (tokens, IDs) must be provided via .env file.

Environment Variables:
    BOT_TOKEN: Main user-facing bot token (required)
    ADMIN_BOT_TOKEN: Admin bot token (optional)
    ADMIN_IDS: Comma-separated admin user IDs
    DB_PATH: Database file path
    CHANNEL_ID: Telegram channel for posting
    INSTAGRAM_WEBHOOK: Webhook URL for Instagram integration
"""

import os
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables from .env file
load_dotenv()

# ===========================================
# Path Configuration
# ===========================================
BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = PROJECT_ROOT / "assets"
BRANDS_JSON = ASSETS_DIR / "brands.json"
LOGOS_DIR = ASSETS_DIR / "logos"

# ===========================================
# Bot Configuration
# ===========================================
BOT_TOKEN = os.getenv("BOT_TOKEN") or ""
ADMIN_BOT_TOKEN = os.getenv("ADMIN_BOT_TOKEN") or ""
CHANNEL_ID = os.getenv("CHANNEL_ID") or ""
INSTAGRAM_WEBHOOK = os.getenv("INSTAGRAM_WEBHOOK") or ""

# ===========================================
# Database Configuration
# ===========================================
DB_PATH = os.getenv("DB_PATH", str(DATA_DIR / "modamaker.db"))

# ===========================================
# Admin Configuration
# ===========================================
# Parse comma-separated admin IDs
ADMIN_IDS = {
    int(x)
    for x in (os.getenv("ADMIN_IDS", "") or "").replace(" ", "").split(",")
    if x.isdigit()
}

# ===========================================
# Default Styling
# ===========================================
FIT_MODE_DEFAULT = os.getenv("FIT_MODE", "contain_blur")
GRAVITY_DEFAULT = os.getenv("GRAVITY", "center")

# Caption box styling
BOX_ALPHA = int(os.getenv("BOX_ALPHA", "28"))
BOX_RADIUS = int(os.getenv("BOX_RADIUS", "12"))
BOX_SHADOW = int(os.getenv("BOX_SHADOW", "25"))
BOX_BLUR = int(os.getenv("BOX_BLUR", "3"))
PAD_X = int(os.getenv("PAD_X", "14"))
PAD_Y = int(os.getenv("PAD_Y", "10"))

# Panel styling
PANEL_MODE = os.getenv("PANEL_MODE", "lighten")
PANEL_LIGHTEN = float(os.getenv("PANEL_LIGHTEN", "0.65"))
PANEL_STROKE = int(os.getenv("PANEL_STROKE", "2"))
