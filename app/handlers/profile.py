"""
User profile and style settings handler.

Handles:
- Profile display
- Font selection from assets/fonts/
- Font size adjustment
- Text alignment settings
- Box style customization

Author: Sajjad Mazaherizaveh
"""

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from pathlib import Path

from ..db import get_user, get_settings, upsert_settings

router = Router()

# Available font sizes
FONT_SIZES: list[int] = [32, 36, 40, 44]
RECOMMENDED_FONT_SIZE = 36

TEXT_ALIGNS = {
    'right': '↦ راست‌چین',
    'center': '↔ وسط‌چین',
    'left': '↤ چپ‌چین'
}


def get_available_fonts() -> list[str]:
    """Scan assets/fonts/ for available font files."""
    fonts_dir = Path(__file__).parent.parent.parent / "assets" / "fonts"
    if not fonts_dir.exists():
        return []
    fonts = [f.stem for f in fonts_dir.glob("*.ttf")]
    fonts += [f.stem for f in fonts_dir.glob("*.otf")]
    return sorted(fonts)


def _style_menu_kb() -> InlineKeyboardMarkup:
    """Main style settings menu keyboard."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔤 انتخاب فونت", callback_data="style|fontmenu"),
                InlineKeyboardButton(text="🔠 سایز فونت", callback_data="style|sizemenu"),
            ],
            [
                InlineKeyboardButton(text="📐 تراز متن", callback_data="style|alignmenu"),
            ],
            [
                InlineKeyboardButton(text="🧊 استایل باکس کپشن", callback_data="style|boxstyle"),
            ]
        ]
    )


@router.message(Command("profile"))
async def cmd_profile(m: Message):
    """Show user profile with stats."""
    u = get_user(m.from_user.id)
    if not u:
        await m.answer("پروفایلی یافت نشد.")
        return

    _, username, phone, joined_at, last_seen, used, limit_q = u
    st = get_settings(m.from_user.id)
    font_name = st[6] if st and len(st) > 6 else "VazirMatn"
    font_size = int(st[7]) if st and len(st) > 7 and st[7] is not None else RECOMMENDED_FONT_SIZE

    remaining = max(0, int(limit_q) - int(used))
    text = (
        "👤 پروفایل شما\n"
        f"• شناسه: @{username or '-'}\n"
        f"• تلفن: {phone or '-'}\n"
        f"\n💰 موجودی حساب: {remaining} کوین\n"
        f"🌟 کل استوری‌های ساخته‌شده: {int(used)}\n"
        f"\n🎨 استایل فعال: {font_name} | سایز {font_size}"
    )
    await m.answer(text)


@router.message(F.text.in_({"🎨 استایل", "🔤 فونت"}))
async def cmd_style(m: Message):
    """Show style menu from main keyboard."""
    st = get_settings(m.from_user.id)
    font_name = st[6] if st and len(st) > 6 else "VazirMatn"
    font_size = int(st[7]) if st and len(st) > 7 and st[7] is not None else RECOMMENDED_FONT_SIZE
    text_align = st[8] if st and len(st) > 8 else "center"
    align_label = TEXT_ALIGNS.get(text_align, '↔ وسط‌چین')

    text = (
        "🎨 تنظیمات استایل\n\n"
        f"📝 فونت فعلی:️ {font_name}\n"
        f"🔠 سایز متن: {font_size}\n"
        f"📐 تراز متن: {align_label}\n\n"
        "👇 یکی از گزینه‌های زیر رو انتخاب کن:"
    )
    await m.answer(text, reply_markup=_style_menu_kb())


@router.callback_query(F.data == "style|fontmenu")
async def cb_style_fontmenu(c: CallbackQuery):
    """Show font selection menu."""
    fonts = get_available_fonts()
    if not fonts:
        await c.answer("فونتی موجود نیست.", show_alert=True)
        return

    st = get_settings(c.from_user.id)
    current_font = st[6] if st and len(st) > 6 else "VazirMatn"

    buttons = []
    for font in fonts:
        label = ("✓ " + font) if font == current_font else font
        buttons.append(InlineKeyboardButton(text=label, callback_data=f"style|font|{font}"))

    # Arrange in 2-column grid
    kb_rows = []
    for i in range(0, len(buttons), 2):
        kb_rows.append(buttons[i:i + 2])
    kb_rows.append([InlineKeyboardButton(text="⬅️ بازگشت", callback_data="style|menu")])

    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
    await c.message.edit_text("🔤 یک فونت انتخاب کنید:", reply_markup=kb)
    await c.answer()


@router.callback_query(F.data.startswith("style|font|"))
async def cb_style_font_select(c: CallbackQuery):
    """Handle font selection."""
    font_name = c.data.split("|", 2)[2]
    upsert_settings(c.from_user.id, font_name=font_name)
    await cb_style_fontmenu(c)
    await c.answer(f"✅ فونت به {font_name} تغییر کرد")


@router.callback_query(F.data == "style|sizemenu")
async def cb_style_sizemenu(c: CallbackQuery):
    """Show font size selection menu."""
    st = get_settings(c.from_user.id)
    current_size = int(st[7]) if st and len(st) > 7 and st[7] is not None else RECOMMENDED_FONT_SIZE

    kb_rows = []
    row = []
    for sz in FONT_SIZES:
        label = f"✓ {sz}" if sz == current_size else str(sz)
        if sz == RECOMMENDED_FONT_SIZE and sz != current_size:
            label = f"{label} ⭐"
        row.append(InlineKeyboardButton(text=label, callback_data=f"style|size|{sz}"))
        if len(row) == 2:
            kb_rows.append(row)
            row = []
    if row:
        kb_rows.append(row)
    kb_rows.append([InlineKeyboardButton(text="⬅️ بازگشت", callback_data="style|menu")])

    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
    await c.message.edit_text(
        f"🔠 سایز فونت را انتخاب کنید:\n\nسایز پیشنهادی: {RECOMMENDED_FONT_SIZE}",
        reply_markup=kb,
    )
    await c.answer()


@router.callback_query(F.data.startswith("style|size|"))
async def cb_style_size_select(c: CallbackQuery):
    """Handle font size selection."""
    try:
        size = int(c.data.split("|", 2)[2])
    except Exception:
        await c.answer("سایز نامعتبر است.", show_alert=True)
        return
    upsert_settings(c.from_user.id, font_size=size)
    await cb_style_sizemenu(c)
    await c.answer("✅ سایز فونت تغییر کرد")


@router.callback_query(F.data == "style|menu")
async def cb_style_menu(c: CallbackQuery):
    """Return to main style menu."""
    st = get_settings(c.from_user.id)
    font_name = st[6] if st and len(st) > 6 else "VazirMatn"
    font_size = int(st[7]) if st and len(st) > 7 and st[7] is not None else RECOMMENDED_FONT_SIZE
    text_align = st[8] if st and len(st) > 8 else "center"
    align_label = TEXT_ALIGNS.get(text_align, '↔ وسط‌چین')

    text = (
        "🎨 تنظیمات استایل\n\n"
        f"📝 فونت فعلی:️ {font_name}\n"
        f"🔠 سایز متن: {font_size}\n"
        f"📐 تراز متن: {align_label}\n\n"
        "👇 یکی از گزینه‌های زیر رو انتخاب کن:"
    )
    await c.message.edit_text(text, reply_markup=_style_menu_kb())
    await c.answer()


@router.callback_query(F.data == "style|alignmenu")
async def cb_style_alignmenu(c: CallbackQuery):
    """Show text alignment selection menu."""
    st = get_settings(c.from_user.id)
    current_align = st[8] if st and len(st) > 8 else "center"

    row = []
    for align_key, align_label in TEXT_ALIGNS.items():
        label = f"✓ {align_label}" if align_key == current_align else align_label
        row.append(InlineKeyboardButton(text=label, callback_data=f"style|align|{align_key}"))

    kb = InlineKeyboardMarkup(inline_keyboard=[
        row,
        [InlineKeyboardButton(text="⬅️ بازگشت", callback_data="style|menu")]
    ])
    await c.message.edit_text("📐 تراز متن را انتخاب کنید:", reply_markup=kb)
    await c.answer()


@router.callback_query(F.data.startswith("style|align|"))
async def cb_style_align_select(c: CallbackQuery):
    """Handle text alignment selection."""
    align = c.data.split("|", 2)[2]
    if align not in ('left', 'center', 'right'):
        await c.answer("تراز نامعتبر است.", show_alert=True)
        return
    upsert_settings(c.from_user.id, text_align=align)
    await cb_style_alignmenu(c)
    align_label = TEXT_ALIGNS.get(align, align)
    await c.answer(f"✅ تراز متن به {align_label} تغییر کرد")


@router.callback_query(F.data == "style|boxstyle")
async def cb_style_boxstyle(c: CallbackQuery):
    """Redirect to box style settings."""
    from app.handlers.box_style import BOX_COLORS
    from app.db import get_user_settings

    settings = get_user_settings(c.from_user.id)
    box_color = settings.get('box_color', 'olive')
    box_opacity = settings.get('box_opacity', 100)
    color_label = BOX_COLORS.get(box_color, {}).get("label", box_color)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎨 رنگ باکس", callback_data="boxstyle:color")],
        [InlineKeyboardButton(text="🌫 شفافیت", callback_data="boxstyle:opacity")],
        [InlineKeyboardButton(text="⬅️ بازگشت", callback_data="style|menu")],
    ])

    await c.message.edit_text(
        f"🧊 تنظیمات استایل باکس کپشن\n\n"
        f"🎨 رنگ فعلی: {color_label}\n"
        f"🌫 شفافیت: {box_opacity}%",
        reply_markup=kb
    )
    await c.answer()
