"""
Keyboard builders for ModaMaker Telegram bot.

This module contains all reply and inline keyboard definitions used throughout the bot.
Keyboards are built dynamically based on user state and preferences.

===============================================================================
DEMO VERSION NOTICE
===============================================================================
This file shows keyboard structure examples only. Most buttons and rows removed.
Production version includes:
- Full main menu (5 rows, 7 buttons)
- Complete preview keyboard (8 rows, 20+ buttons)
- Dynamic button marking for selected states
===============================================================================
"""

from aiogram.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)


def phone_kb() -> ReplyKeyboardMarkup:
    """Keyboard for requesting user's phone number during registration."""
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 ارسال شماره تماس", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
        selective=True,
    )


def main_menu_kb() -> ReplyKeyboardMarkup:
    """
    Main menu keyboard for registered users.

    Production layout (5 rows):
    - Row 1: Create new story
    - Row 2: Profile | Style
    - Row 3: Tutorial
    - Row 4: Use coupon
    - Row 5: Top up balance
    """
    # DEMO: Only showing 2 rows as example
    rows = [
        [KeyboardButton(text="➕ ساخت استوری جدید")],
        [KeyboardButton(text="👤 پروفایل"), KeyboardButton(text="🎨 استایل")],
        # DEMO: Additional rows removed (Tutorial, Coupon, Top-up)
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def preview_kb(
    token: str,
    fit_mode: str,
    gravity: str,
    preset: str,
    text_style: str,
    img_scale: float,
    caption_mode: str,
    has_logo: bool = False,
    logo_hidden: bool = False,
) -> InlineKeyboardMarkup:
    """
    Build inline keyboard for live preview sessions.

    This keyboard provides real-time style adjustment controls.

    Production version includes 8 rows:
    - Presets (luxury, classic, minimal, editorial)
    - Text styles (white, black, glass, plain, custom)
    - Caption position (auto, bottom, center)
    - Scale controls (+/-)
    - Fit mode (cover, blur, solid)
    - Gravity (top, center, bottom)
    - Logo toggle (if brand detected)
    - Export button
    """

    def mark(label: str, value: str, current: str) -> str:
        """Add bullet marker to currently selected option."""
        return ("•" + label) if value == current else label

    # DEMO: Only showing preset row as example of dynamic keyboard building
    row_preset = [
        InlineKeyboardButton(
            text=mark("لوکس", "luxury_clean", preset),
            callback_data=f"sess|{token}|preset=luxury_clean"
        ),
        InlineKeyboardButton(
            text=mark("کلاسیک", "sale_price", preset),
            callback_data=f"sess|{token}|preset=sale_price"
        ),
        # DEMO: 2 more preset buttons removed (minimal, editorial)
    ]

    # DEMO: Only showing one text style button as example
    row_style = [
        InlineKeyboardButton(
            text=mark("سفید", "white_card", text_style),
            callback_data=f"sess|{token}|tstyle=white_card"
        ),
        # DEMO: 4 more style buttons removed
    ]

    # DEMO: Scale controls example
    scale_txt = f"{img_scale:.2f}"
    row_scale = [
        InlineKeyboardButton(text="➖", callback_data=f"sess|{token}|scale=-"),
        InlineKeyboardButton(text=f"مقیاس {scale_txt}", callback_data=f"sess|{token}|noop"),
        InlineKeyboardButton(text="➕", callback_data=f"sess|{token}|scale=+"),
    ]

    # DEMO: Export button
    row_export = [
        InlineKeyboardButton(
            text="📥 دانلود",
            callback_data=f"sess|{token}|dl=file"
        ),
    ]

    # DEMO: Only 4 rows shown, production has 8+
    keyboard_rows = [
        row_preset,
        row_style,
        row_scale,
        row_export,
    ]

    # DEMO: Logo toggle and other rows removed

    return InlineKeyboardMarkup(inline_keyboard=keyboard_rows)
