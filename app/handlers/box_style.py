"""
Custom caption box style handler.

Allows users to customize their caption box:
- Color selection (preset colors + custom HEX)
- Opacity adjustment (20-100%)
- Live preview generation

Author: Sajjad Mazaherizaveh
"""

import io
import re
from pathlib import Path
from aiogram import Router, F
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    BufferedInputFile,
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from PIL import Image, ImageDraw, ImageFont

from app.db import get_user_settings, update_user_settings
from app.keyboards import main_menu_kb

router = Router()

# ===========================================
# Color Palette
# ===========================================

BOX_COLORS = {
    "glass": {
        "label": "🪟 شیشه‌ای",
        "rgb": (255, 255, 255),
        "text_color": "black"
    },
    "warm_gray": {
        "label": "⬜ خاکستری گرم",
        "rgb": (235, 235, 230),
        "text_color": "black"
    },
    "mocha": {
        "label": "🟤 موکا",
        "rgb": (111, 78, 55),
        "text_color": "white"
    },
    "olive": {
        "label": "🫒 زیتونی",
        "rgb": (120, 130, 90),
        "text_color": "white"
    },
    "champagne": {
        "label": "🥂 شامپاین",
        "rgb": (236, 215, 165),
        "text_color": "black"
    },
    "wine": {
        "label": "🍷 شرابی",
        "rgb": (128, 40, 40),
        "text_color": "white"
    },
    "charcoal": {
        "label": "🌑 ذغالی",
        "rgb": (54, 69, 79),
        "text_color": "white"
    },
    "navy": {
        "label": "🔵 سرمه‌ای",
        "rgb": (25, 45, 75),
        "text_color": "white"
    },
}

OPACITY_OPTIONS = [20, 40, 60, 80, 100]
DEFAULT_OPACITY = 100


class BoxStyleStates(StatesGroup):
    """FSM states for custom HEX input."""
    waiting_custom_hex = State()


# ===========================================
# Helper Functions
# ===========================================

def _hex_to_rgb(hex_color: str) -> tuple:
    """Convert HEX color code to RGB tuple."""
    hex_color = hex_color.lstrip('#')
    return tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))


def _is_valid_hex(hex_color: str) -> bool:
    """Validate HEX color code format."""
    pattern = r'^#?([A-Fa-f0-9]{6})$'
    return bool(re.match(pattern, hex_color))


def _get_text_color_for_bg(rgb: tuple, opacity: int) -> str:
    """Determine appropriate text color based on background luminance."""
    r, g, b = rgb
    luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255
    if opacity < 50:
        return "black"
    return "white" if luminance < 0.5 else "black"


# ===========================================
# Keyboards
# ===========================================

def _box_style_menu_kb() -> InlineKeyboardMarkup:
    """Main box style menu."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎨 رنگ باکس", callback_data="boxstyle:color")],
        [InlineKeyboardButton(text="🌫 شفافیت", callback_data="boxstyle:opacity")],
        [InlineKeyboardButton(text="👁 پیش‌نمایش", callback_data="boxstyle:preview")],
        [InlineKeyboardButton(text="🔙 بازگشت", callback_data="boxstyle:back")],
    ])


def _color_selection_kb() -> InlineKeyboardMarkup:
    """Color selection keyboard with preset colors."""
    buttons = []
    row = []

    for key, color in BOX_COLORS.items():
        row.append(InlineKeyboardButton(
            text=color["label"],
            callback_data=f"boxstyle:setcolor:{key}"
        ))
        if len(row) == 2:
            buttons.append(row)
            row = []

    if row:
        buttons.append(row)

    buttons.append([InlineKeyboardButton(
        text="🎯 کد رنگ HEX سفارشی",
        callback_data="boxstyle:customhex"
    )])
    buttons.append([InlineKeyboardButton(
        text="🔙 بازگشت",
        callback_data="boxstyle:menu"
    )])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def _opacity_selection_kb(current: int) -> InlineKeyboardMarkup:
    """Opacity selection keyboard."""
    buttons = []
    row = []

    for op in OPACITY_OPTIONS:
        mark = "✓ " if op == current else ""
        row.append(InlineKeyboardButton(
            text=f"{mark}{op}%",
            callback_data=f"boxstyle:setopacity:{op}"
        ))
        if len(row) == 3:
            buttons.append(row)
            row = []

    if row:
        buttons.append(row)

    buttons.append([InlineKeyboardButton(
        text="🔙 بازگشت",
        callback_data="boxstyle:menu"
    )])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


# ===========================================
# Preview Generation
# ===========================================

def generate_preview_image(box_color: str, box_opacity: int, custom_hex: str = None) -> bytes:
    """
    Generate a preview image showing the caption box style.

    Creates a 540x960 image with gradient background and sample caption box.
    """
    width, height = 540, 960

    # Create gradient background
    img = Image.new('RGB', (width, height), (180, 160, 150))
    draw = ImageDraw.Draw(img)

    for y in range(height):
        r = int(180 - (y / height) * 40)
        g = int(160 - (y / height) * 30)
        b = int(150 - (y / height) * 20)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Determine box color
    if custom_hex:
        rgb = _hex_to_rgb(custom_hex)
    elif box_color in BOX_COLORS:
        rgb = BOX_COLORS[box_color]["rgb"]
    else:
        rgb = (255, 255, 255)

    alpha = int(255 * box_opacity / 100)

    # Draw box with transparency
    box_layer = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    box_draw = ImageDraw.Draw(box_layer)

    box_margin = 40
    box_height = 200
    box_y = height - box_margin - box_height
    box_rect = [box_margin, box_y, width - box_margin, box_y + box_height]

    box_draw.rounded_rectangle(box_rect, radius=8, fill=(*rgb, alpha))

    img = img.convert('RGBA')
    img = Image.alpha_composite(img, box_layer)

    # Add sample text
    text_color = _get_text_color_for_bg(rgb, box_opacity)
    text_rgb = (255, 255, 255) if text_color == "white" else (30, 30, 30)

    try:
        font_path = Path(__file__).parent.parent.parent / "assets" / "fonts" / "VazirMatn-Bold.ttf"
        if font_path.exists():
            font = ImageFont.truetype(str(font_path), 32)
        else:
            font = ImageFont.load_default()
    except Exception:
        font = ImageFont.load_default()

    draw = ImageDraw.Draw(img)
    text_y = box_y + 80
    draw.text((width // 2 - 50, text_y), "نمونه کپشن", fill=text_rgb, font=font)

    # Convert and return
    img = img.convert('RGB')
    buffer = io.BytesIO()
    img.save(buffer, format='JPEG', quality=90)
    buffer.seek(0)

    return buffer.getvalue()


# ===========================================
# Handlers
# ===========================================

@router.callback_query(F.data == "boxstyle:menu")
async def cb_box_style_menu(c: CallbackQuery, state: FSMContext):
    """Show box style main menu."""
    await state.clear()

    settings = get_user_settings(c.from_user.id)
    box_color = settings.get('box_color', 'olive')
    box_opacity = settings.get('box_opacity', DEFAULT_OPACITY)
    color_label = BOX_COLORS.get(box_color, {}).get("label", box_color)

    await c.message.edit_text(
        f"🧊 تنظیمات باکس سفارشی\n\n"
        f"🎨 رنگ فعلی: {color_label}\n"
        f"🌫 شفافیت: {box_opacity}%",
        reply_markup=_box_style_menu_kb()
    )
    await c.answer()


@router.callback_query(F.data == "boxstyle:color")
async def cb_select_color(c: CallbackQuery):
    """Show color selection menu."""
    await c.message.edit_text(
        "🎨 رنگ باکس کپشن را انتخاب کنید:",
        reply_markup=_color_selection_kb()
    )
    await c.answer()


@router.callback_query(F.data.startswith("boxstyle:setcolor:"))
async def cb_set_color(c: CallbackQuery):
    """Handle color selection."""
    color_key = c.data.split(":")[2]

    if color_key not in BOX_COLORS:
        await c.answer("رنگ نامعتبر!", show_alert=True)
        return

    settings = get_user_settings(c.from_user.id)
    box_opacity = settings.get('box_opacity', DEFAULT_OPACITY)

    update_user_settings(c.from_user.id, box_color=color_key, box_opacity=box_opacity)

    color_label = BOX_COLORS[color_key]["label"]

    await c.message.edit_text(
        f"✅ رنگ ذخیره شد: {color_label}\n🌫 شفافیت: {box_opacity}%",
        reply_markup=_box_style_menu_kb()
    )
    await c.answer("✅ ذخیره شد!")


@router.callback_query(F.data == "boxstyle:opacity")
async def cb_select_opacity(c: CallbackQuery):
    """Show opacity selection menu."""
    settings = get_user_settings(c.from_user.id)
    current = settings.get('box_opacity', DEFAULT_OPACITY)

    await c.message.edit_text(
        "🌫 میزان شفافیت باکس را انتخاب کنید:\n\n"
        "• 20% - خیلی شفاف\n• 60% - متوسط\n• 100% - کاملاً مات",
        reply_markup=_opacity_selection_kb(current)
    )
    await c.answer()


@router.callback_query(F.data.startswith("boxstyle:setopacity:"))
async def cb_set_opacity(c: CallbackQuery):
    """Handle opacity selection."""
    try:
        opacity = int(c.data.split(":")[2])
    except Exception:
        await c.answer("مقدار نامعتبر!", show_alert=True)
        return

    if opacity not in OPACITY_OPTIONS:
        await c.answer("مقدار نامعتبر!", show_alert=True)
        return

    settings = get_user_settings(c.from_user.id)
    box_color = settings.get('box_color', 'olive')

    update_user_settings(c.from_user.id, box_color=box_color, box_opacity=opacity)

    color_label = BOX_COLORS.get(box_color, {}).get("label", box_color)

    await c.message.edit_text(
        f"✅ شفافیت ذخیره شد: {opacity}%\n🎨 رنگ: {color_label}",
        reply_markup=_box_style_menu_kb()
    )
    await c.answer("✅ ذخیره شد!")


@router.callback_query(F.data == "boxstyle:preview")
async def cb_preview(c: CallbackQuery):
    """Generate and show preview image."""
    settings = get_user_settings(c.from_user.id)
    box_color = settings.get('box_color', 'olive')
    box_opacity = settings.get('box_opacity', DEFAULT_OPACITY)

    custom_hex = None
    if box_color.startswith('#'):
        custom_hex = box_color
        box_color = "custom"

    await c.answer("در حال ساخت پیش‌نمایش...")

    try:
        preview_bytes = generate_preview_image(box_color, box_opacity, custom_hex)
        photo = BufferedInputFile(preview_bytes, filename="box_preview.jpg")

        color_label = custom_hex if custom_hex else BOX_COLORS.get(box_color, {}).get("label", box_color)

        await c.message.delete()
        await c.message.answer_photo(
            photo=photo,
            caption=f"👁 پیش‌نمایش\n🎨 رنگ: {color_label}\n🌫 شفافیت: {box_opacity}%",
            reply_markup=_box_style_menu_kb()
        )
    except Exception as e:
        await c.message.edit_text(
            f"❌ خطا در ساخت پیش‌نمایش:\n{e}",
            reply_markup=_box_style_menu_kb()
        )


@router.callback_query(F.data == "boxstyle:back")
async def cb_box_style_back(c: CallbackQuery, state: FSMContext):
    """Return to main menu."""
    await state.clear()
    await c.message.delete()
    await c.message.answer("🏠 منوی اصلی", reply_markup=main_menu_kb())
    await c.answer()
