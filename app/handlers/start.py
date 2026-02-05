"""
User onboarding and registration handler.

This module handles:
- /start command and welcome flow
- Phone number collection
- Display name / shop name registration
- Welcome bonus credit
- Tutorial display
- Coupon redemption

Flow:
1. User sends /start
2. If no phone → request phone
3. If no display name → request name
4. Grant welcome bonus (15 coins)
5. Show main menu

Author: Sajjad Mazaherizaveh
"""

from aiogram import Router, F, Bot
from aiogram.types import Message, FSInputFile
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from aiogram.filters import Command
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from pathlib import Path

from app.db import (
    ensure_schema,
    upsert_user,
    get_user,
    set_phone,
    get_display_name,
    set_display_name,
    add_credit,
    redeem,
)
from app.keyboards import phone_kb, main_menu_kb
from app.config import ADMIN_IDS, ADMIN_BOT_TOKEN

router = Router()

# Welcome bonus for new users
WELCOME_BONUS_COINS = 15

WELCOME = (
    "👋 به Moda Maker خوش آمدید!\n\n"
    "مُدا میکر یک ربات هوش مصنوعی برای ساخت سریع و حرفه‌ای استوری اینستاگرام است.\n\n"
    "برای ساخت استوری لازم نیست دکمه‌ای بزنید؛ هر وقت خواستید عکس‌ها را همینجا آپلود کنید "
    "یا از چت‌های دیگر فوروارد کنید.\n\n"
    "🖼️ کافیست ۱ تا ۴ عکس از محصول خود را در قالب آلبوم تلگرام برای ربات ارسال کنید.\n"
    "✍️ کپشن آلبوم، متن روی استوری شما خواهد بود.\n"
    "🎛️ بعد از آن می‌توانید چینش و ظاهر استوری را تنظیم کرده\n"
    "و خروجی نهایی را دریافت کنید.\n\n"
    "📱 برای فعال‌سازی دسترسی و شروع ساخت استوری،\n"
    "لطفاً شماره تلفن خود را با ربات به اشتراک بگذارید."
)


def _intro_image_path() -> Path:
    """Get path to intro image asset."""
    return Path(__file__).resolve().parents[2] / "assets" / "introimage.jpg"


class UserRedeemCoupon(StatesGroup):
    """FSM states for coupon redemption flow."""
    waiting_for_coupon = State()


class UserOnboarding(StatesGroup):
    """FSM states for user registration flow."""
    waiting_for_name = State()


def _redeem_kb() -> ReplyKeyboardMarkup:
    """Keyboard for coupon redemption with skip option."""
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="⏭️ ادامه (/skip)")]],
        resize_keyboard=True,
    )


@router.message(Command("start"))
async def start(m: Message, state: FSMContext):
    """
    Handle /start command.

    Workflow:
    1. Ensure database is ready
    2. Create/update user record
    3. Check if phone is registered
    4. Check if display name is set
    5. Show appropriate next step or main menu
    """
    ensure_schema()
    upsert_user(m.from_user.id, username=m.from_user.username)
    user = get_user(m.from_user.id)

    # Step 1: Request phone if not registered
    if not user or not user[2]:
        await state.clear()
        img = _intro_image_path()
        if img.exists():
            try:
                await m.answer_photo(
                    FSInputFile(str(img)),
                    caption=WELCOME,
                    reply_markup=phone_kb(),
                )
                return
            except Exception:
                pass
        await m.answer(WELCOME, reply_markup=phone_kb())
        return

    # Step 2: Request display name if not set
    if not get_display_name(m.from_user.id):
        await state.set_state(UserOnboarding.waiting_for_name)
        await m.answer(
            "لطفاً اسم خودتان یا نام آنلاین‌شاپ را ارسال کنید:\n"
            "(مثال: زهرا / ZaraShop)",
            reply_markup=ReplyKeyboardRemove(),
        )
        return

    # Step 3: Registration complete, show main menu
    await state.clear()
    await m.answer(
        "✅ ثبت‌نام شما انجام شد.\n\n"
        "برای ساخت استوری لازم نیست دکمه‌ای بزنید؛ هر وقت خواستید عکس‌ها را همینجا آپلود کنید "
        "یا از چت‌های دیگر فوروارد کنید.\n\n"
        "📸 یک آلبوم ۱ تا ۴ عکس ارسال کنید.",
        reply_markup=main_menu_kb(),
    )


@router.message(F.contact)
async def on_contact(m: Message, state: FSMContext):
    """Handle phone number submission via contact sharing."""
    ensure_schema()
    upsert_user(m.from_user.id, username=m.from_user.username)

    if not m.contact or not m.contact.phone_number:
        await m.answer("شماره معتبر دریافت نشد. لطفاً دوباره ارسال کنید.")
        return

    set_phone(m.from_user.id, m.contact.phone_number)

    # Phone registered, now get display name
    if not get_display_name(m.from_user.id):
        await state.set_state(UserOnboarding.waiting_for_name)
        await m.answer(
            "✅ شماره شما ثبت شد.\n\n"
            "حالا لطفاً اسم خودتان یا نام آنلاین‌شاپ را ارسال کنید:",
            reply_markup=ReplyKeyboardRemove(),
        )
        return

    await state.clear()
    await m.answer(
        "✅ ثبت‌نام شما انجام شد.\n\n"
        "📸 یک آلبوم ۱ تا ۴ عکس ارسال کنید.",
        reply_markup=main_menu_kb(),
    )


@router.message(UserOnboarding.waiting_for_name)
async def on_name(m: Message, state: FSMContext):
    """Handle display name submission."""
    txt = (m.text or "").strip()
    ok = set_display_name(m.from_user.id, txt)

    if not ok:
        await m.answer("لطفاً یک نام کوتاه و معتبر ارسال کنید.")
        await state.set_state(UserOnboarding.waiting_for_name)
        return

    # Give welcome bonus
    add_credit(m.from_user.id, WELCOME_BONUS_COINS)

    await state.clear()
    await m.answer(
        f"✅ ثبت‌نام با موفقیت انجام شد.\n\n"
        f"🎁 به مناسبت عضویت، {WELCOME_BONUS_COINS} مُداکوین رایگان به شما هدیه داده شد!\n\n"
        "📸 یک آلبوم ۱ تا ۴ عکس ارسال کنید.",
        reply_markup=main_menu_kb(),
    )

    # Show tutorial after registration
    await tutorial(m)

    # Notify admins via admin bot
    if ADMIN_BOT_TOKEN:
        try:
            admin_bot = Bot(ADMIN_BOT_TOKEN)
            for aid in ADMIN_IDS:
                try:
                    await admin_bot.send_message(
                        aid,
                        f"📥 ثبت‌نام کاربر کامل شد: @{m.from_user.username or '-'} (id={m.from_user.id})",
                    )
                except Exception:
                    pass
            await admin_bot.session.close()
        except Exception:
            pass


@router.message(F.text == "📚 آموزش")
async def tutorial(m: Message):
    """Display comprehensive tutorial message."""
    text = (
        "📚 آموزش کامل کار با Moda Maker\n\n"
        "مُدا میکر به شما کمک می‌کند فقط با چند عکس،\n"
        "در چند ثانیه یک استوری حرفه‌ای و آماده انتشار بسازید.\n\n"
        "🔹 مرحله 1: ارسال عکس‌ها\n"
        "یک آلبوم تلگرام شامل ۱ تا ۴ عکس ارسال کنید.\n\n"
        "🔹 مرحله 2: نوشتن متن استوری\n"
        "کپشن آلبوم = متن استوری شما\n\n"
        "🔹 مرحله 3: پیش‌نمایش و تنظیمات استایل\n"
        "با دکمه‌ها تنظیمات را تغییر دهید.\n\n"
        "🔹 مرحله 4: خروجی و انتشار\n"
        "فایل نهایی را دانلود یا مستقیماً منتشر کنید.\n\n"
        f"🎁 هر کاربر جدید {WELCOME_BONUS_COINS} استوری آزمایشی رایگان دریافت می‌کند."
    )
    await m.answer(text)


@router.message(F.text == "🎟️ استفاده از کوپن")
async def btn_coupon(m: Message, state: FSMContext):
    """Handle coupon button press."""
    await state.set_state(UserRedeemCoupon.waiting_for_coupon)
    await m.answer("کد کوپن را ارسال کنید:", reply_markup=_redeem_kb())


@router.message(Command("redeem"))
@router.message(Command("coupon"))
async def cmd_redeem_coupon(m: Message, state: FSMContext):
    """Handle /redeem command."""
    parts = (m.text or "").strip().split(maxsplit=1)
    if len(parts) < 2:
        await m.answer("راهنما: /redeem <COUPON>\nمثال: /redeem ABC123")
        return

    code = parts[1].strip()
    added = redeem(code, m.from_user.id)

    if added > 0:
        await m.answer(f"✅ {added} مُدا کوین به حساب شما اضافه شد.", reply_markup=main_menu_kb())
    else:
        await m.answer("❌ کوپن نامعتبر/منقضی است یا برای شما نیست.", reply_markup=main_menu_kb())
    await state.clear()


@router.message(UserRedeemCoupon.waiting_for_coupon)
async def redeem_coupon_waiting(m: Message, state: FSMContext):
    """Handle coupon code input during FSM state."""
    text = (m.text or "").strip()

    # Allow skip
    if text.lower() == "/skip" or text == "⏭️ ادامه (/skip)":
        await state.clear()
        await m.answer("باشه.", reply_markup=main_menu_kb())
        return

    added = redeem(text, m.from_user.id)

    if added > 0:
        await m.answer(f"✅ {added} مُدا کوین به حساب شما اضافه شد.", reply_markup=main_menu_kb())
    else:
        await m.answer("❌ کوپن نامعتبر/منقضی است یا برای شما نیست.", reply_markup=main_menu_kb())
    await state.clear()
