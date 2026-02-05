"""
Core story generation handler.

This module handles the main story creation workflow:
- Album photo reception and batching
- Story generation with story_engine
- Live preview sessions with real-time adjustments
- Caption editing
- Export (download/share)

Key Components:
- Draft: Holds photos awaiting processing
- AlbumBatch: Handles multiple forwarded albums
- StorySession: Active preview session with all settings

Technical Notes:
- Telegram sends media group photos as separate messages
- We use async timers to batch them together
- Sessions are stored in memory (cleared on restart)

Author: Sajjad Mazaherizaveh

===============================================================================
DEMO VERSION NOTICE
===============================================================================
This file shows the handler structure and data models only.
Most handler implementations removed. Production version includes:
- Full album batching with 2-second timers
- Complete session callback handling (20+ actions)
- Caption editing flow
- Export functionality
===============================================================================
"""

import os
import tempfile
import secrets
import time
import asyncio
import re
from typing import Dict, Tuple, List
from dataclasses import dataclass, field

from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    Message,
    CallbackQuery,
    FSInputFile,
)

from ..db import get_user, upsert_user
from ..keyboards import preview_kb

router = Router()


# ===========================================
# Text Alignment Detection
# ===========================================

def detect_text_align(text: str) -> str:
    """
    Detect optimal text alignment based on language.

    Algorithm:
    - Count RTL characters (Persian/Arabic/Hebrew)
    - Count LTR characters (Latin/English)
    - >70% RTL → right align
    - <30% RTL → left align
    - Mixed → center
    """
    if not text or not text.strip():
        return "center"

    rtl_pattern = re.compile(
        r'[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF\u0590-\u05FF]'
    )
    ltr_pattern = re.compile(r'[A-Za-z]')

    rtl_count = len(rtl_pattern.findall(text))
    ltr_count = len(ltr_pattern.findall(text))

    total = rtl_count + ltr_count
    if total == 0:
        return "center"

    rtl_ratio = rtl_count / total

    if rtl_ratio > 0.7:
        return "right"
    elif rtl_ratio < 0.3:
        return "left"
    else:
        return "center"


# ===========================================
# Data Classes
# ===========================================

@dataclass
class Draft:
    """Holds album photos waiting for processing."""
    file_ids: List[str] = field(default_factory=list)
    base_text: str = ""
    media_group_id: str | None = None
    timer: asyncio.Task | None = None


@dataclass
class AlbumBatch:
    """Holds multiple albums when user forwards several posts at once."""
    albums: List[Draft] = field(default_factory=list)
    timer: asyncio.Task | None = None


@dataclass
class StorySession:
    """Active preview session with all current settings."""
    paths: List[str]
    caption: str
    fit: str
    grav: str
    preset: str
    text_style: str
    img_scale: float
    caption_mode: str
    hero_index: int
    font_name: str = "VazirMatn"
    font_size: int = 36
    text_align: str = "center"
    has_logo: bool = False
    logo_hidden: bool = False
    ts: float = field(default_factory=time.time)


# In-memory storage
drafts: Dict[Tuple[int, int], Draft] = {}
sessions: Dict[str, StorySession] = {}


# ===========================================
# Handlers (DEMO - Simplified)
# ===========================================

@router.message(F.photo)
async def on_photo(m: Message, state: FSMContext):
    """
    Handle incoming photos.

    DEMO: Simplified - only shows structure.
    Production version:
    1. Checks if user has coins
    2. Batches photos from same media_group
    3. Triggers processing after 2s pause
    4. Handles multiple forwarded albums
    """
    upsert_user(m.from_user.id, username=m.from_user.username)

    # DEMO: Coin check
    u = get_user(m.from_user.id)
    used, limit_q = (u[5], u[6]) if u else (0, 1)

    if used >= limit_q:
        await m.answer("❗️ موجودی کوین شما تمام شده است. (DEMO)")
        return

    # DEMO: Album batching logic removed
    # Production version batches photos and processes after pause

    await m.answer("📸 عکس دریافت شد. (DEMO - پردازش غیرفعال)")


@router.callback_query(F.data.startswith("sess|"))
async def cb_session(c: CallbackQuery):
    """
    Handle all session callbacks (style changes, export, etc.).

    Callback format: sess|{token}|{action}

    DEMO: Shows callback structure only.
    Production version handles 20+ actions:
    - preset=xxx: Change preset
    - tstyle=xxx: Change text style
    - fit=xxx: Change fit mode
    - grav=xxx: Change gravity
    - scale=+/-: Adjust scale
    - cap=xxx: Change caption mode
    - hero=next: Cycle hero image
    - logo=hide/show: Toggle logo
    - edit_caption: Enter caption edit mode
    - dl=file: Export as file
    """
    try:
        _, token, action = c.data.split("|", 2)
    except ValueError:
        await c.answer("نا معتبر است.", show_alert=True)
        return

    s = sessions.get(token)
    if not s:
        await c.answer("پیش‌نمایش منقضی شده.", show_alert=True)
        return

    # DEMO: Action handling removed
    # Production version regenerates story with new settings

    await c.answer("DEMO - تغییرات غیرفعال")


@router.message(F.text == "➕ ساخت استوری جدید")
async def btn_new_story(m: Message):
    """Handle new story button."""
    await m.answer(
        "📸 یک آلبوم ۱ تا ۴ عکس ارسال کنید.\n"
        "✍️ کپشن آلبوم، متن روی استوری شما خواهد بود.\n\n"
        "⚠️ DEMO - پردازش غیرفعال است."
    )


# DEMO: Additional handlers removed
# Production version includes:
# - btn_profile: Show user stats and settings
# - Caption edit flow with FSM
# - Export handlers for file/share
