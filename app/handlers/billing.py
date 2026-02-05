"""
Billing and Payment Handler

This module handles the credit purchase flow:
1. Plan selection (different coin packages)
2. Discount code application
3. Payment card display (with auto-expiration)
4. Receipt upload
5. Admin notification for approval

Features:
- Multiple pricing plans with optional "was/now" pricing
- Discount code integration
- Time-limited payment cards (auto-delete after 30 min)
- Admin notification via separate admin bot
- FSM-based conversation flow

Author: Sajjad Mazaherizaveh

===============================================================================
DEMO VERSION NOTICE
===============================================================================
This is a portfolio/showcase version with the following modifications:
- cb_confirm(): Payment card selection returns placeholder, no DB record created
- on_receipt_photo(): Receipt storage and admin notification disabled
- Auto-deletion task scheduling removed

UI flow and discount code logic are functional for demonstration.
===============================================================================
"""

import asyncio
import time
from dataclasses import dataclass
import tempfile
import os

from aiogram import Bot, Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    FSInputFile,
)

from ..config import ADMIN_IDS, ADMIN_BOT_TOKEN
from ..db import (
    pick_random_payment_card,
    create_payment,
    attach_payment_card,
    mark_payment_receipt,
    expire_payment,
    get_payment,
)
from ..keyboards import main_menu_kb
from ..services.discount import validate_discount_code, apply_discount_code, calculate_discount

router = Router()


# =====================
# FSM States
# =====================

class BuyModaCoin(StatesGroup):
    """FSM states for purchase flow."""
    waiting_for_receipt = State()
    waiting_for_discount_code = State()


# =====================
# Plan Definitions
# =====================

@dataclass(frozen=True)
class Plan:
    """Represents a purchasable coin package."""
    key: str
    title: str
    coins: int
    price_toman: int
    old_price_toman: int | None = None  # For showing "was X, now Y" pricing


# DEMO: Only one plan shown as example
# Production version has 4 plans with tiered pricing
PLANS: dict[str, Plan] = {
    "starter": Plan(key="starter", title="Starter Plan", coins=100, price_toman=200_000),
    # DEMO: 3 more plans removed (Pro, Premium, Enterprise)
}


# =====================
# Helpers
# =====================

def _fmt_toman(n: int) -> str:
    """Format number with thousand separators."""
    return f"{int(n):,}"


def _plans_kb() -> InlineKeyboardMarkup:
    """Generate plan selection keyboard."""
    # DEMO: Shows keyboard building pattern with one plan
    # Production version iterates over all plans dynamically
    p = PLANS["starter"]
    rows = [
        [InlineKeyboardButton(
            text=f"✨ {p.title} | 🎁 {p.coins} coins | 💰 {_fmt_toman(p.price_toman)}",
            callback_data=f"buy|plan|{p.key}"
        )],
        # DEMO: 3 more plan rows removed
        [InlineKeyboardButton(text="⬅️ Back", callback_data="buy|back|menu")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _confirm_kb(plan_key: str, discount_code: str = None, discount_amount: int = 0) -> InlineKeyboardMarkup:
    """Generate order confirmation keyboard."""
    # DEMO: Simplified keyboard structure
    rows = [
        [InlineKeyboardButton(text="🎫 Add Discount", callback_data=f"buy|adddiscount|{plan_key}")],
        [InlineKeyboardButton(text="✅ Confirm", callback_data=f"buy|confirm|{plan_key}")],
        # DEMO: Discount display and back button logic removed
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _card_kb(payment_id: int) -> InlineKeyboardMarkup:
    """Generate payment card keyboard."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📷 Upload Payment Receipt", callback_data=f"buy|receipt|{payment_id}")],
            [InlineKeyboardButton(text="⬅️ Back", callback_data="buy|back|menu")],
        ]
    )


def _receipt_kb() -> InlineKeyboardMarkup:
    """Generate receipt upload keyboard."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Cancel", callback_data="buy|back|menu")]]
    )


# =====================
# Admin Bot Singleton
# =====================

_admin_bot: Bot | None = None


def _get_admin_bot() -> Bot | None:
    """Get or create admin bot instance."""
    global _admin_bot
    if not ADMIN_BOT_TOKEN:
        return None
    if _admin_bot is None:
        _admin_bot = Bot(ADMIN_BOT_TOKEN)
    return _admin_bot


async def _notify_admins_with_receipt(*, user: Message, payment_row, receipt_file_id: str) -> None:
    """
    Send payment receipt to all admins via admin bot.

    Note: File IDs are not reusable across bot tokens, so we download
    via user bot and re-upload via admin bot.
    """
    pid, user_id, username, plan_key, coins, price_toman, status, created_at, *_ = payment_row

    caption = (
        "💳 Payment Request\n"
        f"• Payment #{pid}\n"
        f"• User: {user_id} — @{username or '-'}\n"
        f"• Plan: {PLANS.get(plan_key, Plan(plan_key, plan_key, coins, price_toman)).title}\n"
        f"• Amount: {coins} coins\n"
        f"• Price: {_fmt_toman(price_toman)}\n"
        f"• Time: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(int(created_at)))}\n"
    )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text="✅ Approve", callback_data=f"admin|payapprove|{pid}"),
            InlineKeyboardButton(text="❌ Reject", callback_data=f"admin|payreject|{pid}"),
        ]]
    )

    admin_bot = _get_admin_bot()
    if not admin_bot:
        return

    tmp_path = None
    try:
        # Download receipt via user bot
        f = await user.bot.get_file(receipt_file_id)
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".jpg")
        tmp_path = tmp.name
        tmp.close()
        await user.bot.download_file(f.file_path, destination=tmp_path)

        # Send to each admin via admin bot
        for aid in (int(a) for a in ADMIN_IDS):
            try:
                await admin_bot.send_photo(aid, FSInputFile(tmp_path), caption=caption, reply_markup=kb)
            except Exception:
                pass
    except Exception:
        # Fallback: send text only
        for aid in (int(a) for a in ADMIN_IDS):
            try:
                await admin_bot.send_message(aid, caption, reply_markup=kb)
            except Exception:
                pass
    finally:
        if tmp_path:
            try:
                os.remove(tmp_path)
            except Exception:
                pass


# =====================
# Auto-Expiration
# =====================

_pending_delete_tasks: dict[int, asyncio.Task] = {}


async def _delete_card_message_later(bot: Bot, chat_id: int, message_id: int, payment_id: int, expires_at: int):
    """Background task to auto-delete payment card after TTL."""
    delay = max(0, int(expires_at) - int(time.time()))
    await asyncio.sleep(delay)
    try:
        await bot.delete_message(chat_id, message_id)
    except Exception:
        pass
    try:
        expire_payment(int(payment_id))
    except Exception:
        pass


# =====================
# Discount State
# =====================

_user_discounts: dict[int, dict] = {}


def _get_order_summary(p: Plan, user_id: int) -> tuple[str, int, str | None, int]:
    """
    Calculate order summary including any applied discount.

    Returns: (text, final_price, discount_code, discount_amount)
    """
    discount_info = _user_discounts.get(user_id)
    discount_code = None
    discount_amount = 0
    final_price = p.price_toman

    if discount_info:
        discount_code = discount_info['code']
        discount_amount = int(calculate_discount(discount_info, p.price_toman))
        final_price = p.price_toman - discount_amount

    price_txt = f"{_fmt_toman(p.price_toman)}"
    if p.old_price_toman:
        price_txt = f"{_fmt_toman(p.price_toman)} (was {_fmt_toman(p.old_price_toman)})"

    text = (
        "🧾 Order Confirmation\n"
        f"• Plan: {p.title}\n"
        f"• Amount: {p.coins} coins\n"
        f"• Price: {price_txt}\n"
    )

    if discount_code:
        text += f"• 🎫 Discount Code: {discount_code}\n"
        text += f"• 💰 Discount: {_fmt_toman(discount_amount)}\n"
        text += f"• ✅ Final Price: <b>{_fmt_toman(final_price)}</b>\n"

    text += "\nClick 'Confirm & Pay' to proceed:"

    return text, final_price, discount_code, discount_amount


# =====================
# Handlers
# =====================

@router.message(Command("topup"))
@router.message(F.text == "💳 Top Up")
async def open_topup(m: Message):
    """Show available plans."""
    text = (
        "✨ To use ModaMaker, you need coins.\n"
        "🌟 1 coin = 1 story generated\n\n"
        "✅ Coins never expire.\n"
        "⚠️ Coins are non-transferable.\n\n"
        "Select a plan to purchase:"
    )
    await m.answer(text, reply_markup=main_menu_kb())
    await m.answer("Available Plans:", reply_markup=_plans_kb())


@router.callback_query(F.data == "buy|back|menu")
async def cb_back_menu(c: CallbackQuery, state: FSMContext):
    """Return to plan selection."""
    await state.clear()
    try:
        await c.message.edit_text("Available Plans:", reply_markup=_plans_kb())
    except Exception:
        await c.message.answer("Available Plans:", reply_markup=_plans_kb())
    await c.answer()


@router.callback_query(F.data.startswith("buy|plan|"))
async def cb_plan(c: CallbackQuery):
    """Handle plan selection."""
    plan_key = c.data.split("|", 2)[2]
    p = PLANS.get(plan_key)
    if not p:
        await c.answer("Invalid plan.", show_alert=True)
        return

    _user_discounts.pop(c.from_user.id, None)

    text, final_price, discount_code, discount_amount = _get_order_summary(p, c.from_user.id)
    await c.message.edit_text(text, reply_markup=_confirm_kb(plan_key, discount_code, discount_amount), parse_mode="HTML")
    await c.answer()


@router.callback_query(F.data.startswith("buy|adddiscount|"))
async def cb_add_discount(c: CallbackQuery, state: FSMContext):
    """Start discount code entry."""
    plan_key = c.data.split("|", 2)[2]
    await state.update_data(plan_key=plan_key)
    await state.set_state(BuyModaCoin.waiting_for_discount_code)

    back_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Back", callback_data=f"buy|backfromdiscount|{plan_key}")]
    ])

    await c.message.edit_text(
        "🎫 Please enter your discount code:",
        reply_markup=back_kb
    )
    await c.answer()


@router.callback_query(F.data.startswith("buy|backfromdiscount|"))
async def cb_back_from_discount(c: CallbackQuery, state: FSMContext):
    """Return from discount entry."""
    plan_key = c.data.split("|", 2)[2]
    p = PLANS.get(plan_key)

    await state.clear()

    if not p:
        await c.answer("Invalid plan.", show_alert=True)
        return

    text, final_price, discount_code, discount_amount = _get_order_summary(p, c.from_user.id)
    await c.message.edit_text(text, reply_markup=_confirm_kb(plan_key, discount_code, discount_amount), parse_mode="HTML")
    await c.answer()


@router.message(BuyModaCoin.waiting_for_discount_code)
async def process_discount_code(message: Message, state: FSMContext):
    """Process submitted discount code."""
    data = await state.get_data()
    plan_key = data.get('plan_key')

    # Handle commands during discount entry
    if message.text and message.text.startswith("/"):
        p = PLANS.get(plan_key)
        await state.clear()
        if p:
            text, final_price, discount_code, discount_amount = _get_order_summary(p, message.from_user.id)
            await message.answer(text, reply_markup=_confirm_kb(plan_key, discount_code, discount_amount), parse_mode="HTML")
        else:
            await message.answer("Error. Please try again.", reply_markup=main_menu_kb())
        return

    p = PLANS.get(plan_key)

    if not p:
        await state.clear()
        await message.answer("Error processing request.", reply_markup=main_menu_kb())
        return

    code = message.text.strip()
    is_valid, msg, discount_info = validate_discount_code(code, message.from_user.id, p.price_toman)

    if not is_valid:
        back_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Back", callback_data=f"buy|backfromdiscount|{plan_key}")]
        ])
        await message.answer(f"{msg}\n\nEnter another code or:", reply_markup=back_kb)
        return

    _user_discounts[message.from_user.id] = discount_info

    await state.clear()

    text, final_price, discount_code, discount_amount = _get_order_summary(p, message.from_user.id)
    await message.answer(
        f"✅ Discount applied!\n\n{text}",
        reply_markup=_confirm_kb(plan_key, discount_code, discount_amount),
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("buy|removediscount|"))
async def cb_remove_discount(c: CallbackQuery):
    """Remove applied discount code."""
    plan_key = c.data.split("|", 2)[2]
    p = PLANS.get(plan_key)
    if not p:
        await c.answer("Invalid plan.", show_alert=True)
        return

    _user_discounts.pop(c.from_user.id, None)

    text, final_price, discount_code, discount_amount = _get_order_summary(p, c.from_user.id)
    await c.message.edit_text(text, reply_markup=_confirm_kb(plan_key, discount_code, discount_amount), parse_mode="HTML")
    await c.answer("🗑 Discount removed")


@router.callback_query(F.data.startswith("buy|confirm|"))
async def cb_confirm(c: CallbackQuery):
    """Confirm order and show payment card."""
    plan_key = c.data.split("|", 2)[2]
    p = PLANS.get(plan_key)
    if not p:
        await c.answer("Invalid plan.", show_alert=True)
        return

    discount_info = _user_discounts.get(c.from_user.id)
    final_price = p.price_toman
    discount_code = None

    if discount_info:
        discount_code = discount_info['code']
        discount_amount = int(calculate_discount(discount_info, p.price_toman))
        final_price = p.price_toman - discount_amount
        # DEMO: Discount recording removed
        _user_discounts.pop(c.from_user.id, None)

    # DEMO: Payment card selection logic simplified
    # Production version randomly selects from active cards pool
    card = "XXXX-XXXX-XXXX-XXXX"  # DEMO: Placeholder
    owner_name = "Demo Account"

    # DEMO: Payment record creation simplified
    # Production version creates full payment record with TTL
    pid = 0  # DEMO: No actual payment created

    discount_line = f"🎫 Discount: {discount_code}\n" if discount_code else ""

    await c.message.answer(
        (
            "✅ Order Created (DEMO)\n\n"
            f"💰 Amount Due: <b>{_fmt_toman(final_price)}</b>\n"
            f"{discount_line}"
            f"🎁 Credits: {p.coins} coins\n\n"
            "⚠️ This is a demo version.\n"
            "Payment processing has been disabled.\n\n"
            f"<code>{card}</code>\n👤 {owner_name}"
        ),
        reply_markup=_plans_kb(),
        parse_mode="HTML",
    )

    # DEMO: Auto-deletion task and card attachment removed
    # Production version schedules message deletion after 30 min

    await c.answer("Demo mode - payment disabled.")


@router.callback_query(F.data.startswith("buy|receipt|"))
async def cb_receipt(c: CallbackQuery, state: FSMContext):
    """Start receipt upload flow."""
    try:
        pid = int(c.data.split("|")[2])
    except Exception:
        await c.answer("Invalid request.", show_alert=True)
        return

    pay = get_payment(pid)
    if not pay or int(pay[1]) != int(c.from_user.id):
        await c.answer("Payment not found.", show_alert=True)
        return

    await state.set_state(BuyModaCoin.waiting_for_receipt)
    await state.update_data(payment_id=pid)

    await c.message.answer(
        "📷 Please send your payment receipt image.",
        reply_markup=_receipt_kb(),
    )
    await c.answer()


@router.message(BuyModaCoin.waiting_for_receipt, F.photo)
async def on_receipt_photo(m: Message, state: FSMContext):
    """Handle receipt photo upload."""
    data = await state.get_data()
    pid = int(data.get("payment_id") or 0)

    # DEMO: Payment validation simplified
    # Production version validates payment exists and belongs to user
    if pid == 0:
        await m.answer("Demo mode - no active payment.", reply_markup=main_menu_kb())
        await state.clear()
        return

    # DEMO: Expiry check removed
    # Production version checks if payment TTL has passed

    receipt_file_id = m.photo[-1].file_id
    # DEMO: Receipt storage removed - mark_payment_receipt not called
    # Production version stores file_id and updates payment status

    await m.answer(
        "✅ Receipt received (DEMO).\n"
        "⚠️ This is a demo version.\n"
        "Admin notification has been disabled.",
        reply_markup=main_menu_kb(),
    )

    # DEMO: Admin notification removed
    # Production version sends receipt to all admins via admin bot

    await state.clear()


@router.message(BuyModaCoin.waiting_for_receipt)
async def on_receipt_other(m: Message):
    """Handle non-photo messages during receipt upload."""
    await m.answer("Please send only a receipt image (photo).")
