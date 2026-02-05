"""
Admin Panel Handler

This module provides administrative functionality via a separate admin bot:
- User management (view, search, ban)
- Payment approval/rejection
- Statistics and analytics
- Broadcast messaging
- Discount code management

Security: Admin bot uses a separate token, completely isolated from user bot.

Author: Sajjad Mazaherizaveh

===============================================================================
DEMO VERSION NOTICE
===============================================================================
This is a portfolio/showcase version with the following modifications:
- cb_pay_approve(): Payment approval and coin crediting disabled
- cb_pay_reject(): Payment rejection and user notification disabled

Admin menu, user listing, and stats display are functional for demonstration.
===============================================================================
"""

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from ..config import ADMIN_IDS, BOT_TOKEN
# DEMO: DB imports removed - not used in demo version

router = Router()


# =====================
# Access Control
# =====================

def is_admin(user_id: int) -> bool:
    """Check if user is an admin."""
    return user_id in [int(a) for a in ADMIN_IDS]


# =====================
# Admin Menu
# =====================

def _admin_menu_kb() -> InlineKeyboardMarkup:
    """Generate admin panel main menu."""
    # DEMO: Only showing 2 buttons as example
    # Production version has 5 buttons across 3 rows
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="👥 Users", callback_data="admin|users"),
            InlineKeyboardButton(text="📊 Stats", callback_data="admin|stats"),
        ],
        # DEMO: Payments, Discounts, Broadcast buttons removed
    ])


@router.message(Command("admin"))
async def cmd_admin(m: Message):
    """Show admin panel."""
    if not is_admin(m.from_user.id):
        await m.answer("⛔ Access denied.")
        return

    # DEMO: Stats removed
    text = (
        "🔐 Admin Panel (DEMO)\n\n"
        "Stats display disabled in demo version."
    )
    await m.answer(text, reply_markup=_admin_menu_kb())


@router.message(Command("start"))
async def cmd_start_admin(m: Message):
    """Handle /start in admin bot."""
    if not is_admin(m.from_user.id):
        await m.answer("⛔ This bot is for administrators only.")
        return

    await m.answer(
        "👋 Welcome to ModaMaker Admin Bot\n\n"
        "Use /admin to open the admin panel.",
    )


# =====================
# User Management
# =====================

@router.callback_query(F.data == "admin|users")
async def cb_admin_users(c: CallbackQuery):
    """Show user management menu."""
    if not is_admin(c.from_user.id):
        await c.answer("Access denied", show_alert=True)
        return

    # DEMO: User count query removed
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔍 Search User", callback_data="admin|usersearch")],
        # DEMO: Recent Users button removed
        [InlineKeyboardButton(text="⬅️ Back", callback_data="admin|menu")],
    ])

    await c.message.edit_text(
        "👥 User Management (DEMO)\n\n"
        "User count query disabled.",
        reply_markup=kb
    )
    await c.answer()


# DEMO: cb_admin_user_recent handler removed
# Production version shows paginated list of recent users with:
# - User ID, username, phone
# - Usage stats (used/limit coins)
# - Join date formatting


# =====================
# Statistics
# =====================

@router.callback_query(F.data == "admin|stats")
async def cb_admin_stats(c: CallbackQuery):
    """Show detailed statistics."""
    if not is_admin(c.from_user.id):
        await c.answer("Access denied", show_alert=True)
        return

    # DEMO: Stats query removed
    # Production version shows: total users, new today/week,
    # total stories, stories today, revenue, pending payments

    text = (
        "📊 Statistics (DEMO)\n\n"
        "Stats queries disabled in demo version.\n"
        "Production displays real-time metrics."
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Back", callback_data="admin|menu")],
    ])

    await c.message.edit_text(text, reply_markup=kb)
    await c.answer()


# DEMO: Payment Management section removed
# Production version includes:
# - cb_admin_payments: Lists pending payments with approve/reject buttons
# - Dynamic button generation per payment
# - Payment details: ID, user, coins, price, timestamp


@router.callback_query(F.data.startswith("admin|payapprove|"))
async def cb_pay_approve(c: CallbackQuery):
    """Approve a payment."""
    if not is_admin(c.from_user.id):
        await c.answer("Access denied", show_alert=True)
        return

    try:
        pid = int(c.data.split("|")[2])
    except Exception:
        await c.answer("Invalid payment ID", show_alert=True)
        return

    # DEMO: Payment approval simplified
    # Production version:
    # 1. Validates payment exists and is pending
    # 2. Atomically approves and adds coins to user
    # 3. Notifies user via user bot
    # 4. Logs admin action for audit

    await c.answer(f"Demo mode - payment approval disabled.", show_alert=True)


@router.callback_query(F.data.startswith("admin|payreject|"))
async def cb_pay_reject(c: CallbackQuery):
    """Reject a payment."""
    if not is_admin(c.from_user.id):
        await c.answer("Access denied", show_alert=True)
        return

    try:
        pid = int(c.data.split("|")[2])
    except Exception:
        await c.answer("Invalid payment ID", show_alert=True)
        return

    # DEMO: Payment rejection simplified
    # Production version:
    # 1. Updates payment status to rejected
    # 2. Notifies user via user bot
    # 3. Logs admin action for audit

    await c.answer(f"Demo mode - payment rejection disabled.", show_alert=True)


# DEMO: Discount Management section removed
# Production version includes:
# - cb_admin_discounts: Menu for discount code management
# - Create code flow with FSM
# - List/delete existing codes

# DEMO: Broadcast section removed
# Production version includes:
# - cb_admin_broadcast: Menu showing user count
# - Compose message with preview
# - Batch sending with progress tracking


# =====================
# Navigation
# =====================

@router.callback_query(F.data == "admin|menu")
async def cb_admin_menu(c: CallbackQuery):
    """Return to admin menu."""
    if not is_admin(c.from_user.id):
        await c.answer("Access denied", show_alert=True)
        return

    # DEMO: Stats removed
    text = (
        "🔐 Admin Panel (DEMO)\n\n"
        "Stats display disabled in demo version."
    )
    await c.message.edit_text(text, reply_markup=_admin_menu_kb())
    await c.answer()
