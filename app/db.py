"""
Database Access Layer for ModaMaker.

This module provides all database operations using SQLite with:
- Automatic schema creation and migrations
- Row factory for dict-like access
- Transaction support for critical operations
- Comprehensive user and payment management

Schema Design:
- users: Core user data with credit system
- user_settings: Per-user UI preferences
- user_profiles: Display names (separate for backward compat)
- codes: Coupon/gift codes with flexible targeting
- payments: Payment records with receipt tracking
- admin_audit: Action logging for admins

Note: Uses parameterized queries throughout for SQL injection prevention.

===============================================================================
DEMO VERSION NOTICE
===============================================================================
This is a portfolio/showcase version with the following modifications:
- redeem(): Credit application logic removed (always returns 0)
- Some payment-related functions referenced in handlers are not implemented

Schema creation, user CRUD, and settings management are fully functional.
===============================================================================
"""

import sqlite3
import time
import logging
from typing import Optional, Tuple
from pathlib import Path

from .config import DB_PATH

logger = logging.getLogger(__name__)

# Ensure DB directory exists
_db_parent = Path(DB_PATH).parent
try:
    _db_parent.mkdir(parents=True, exist_ok=True)
except Exception:
    logger.exception("Failed to ensure DB directory %s", _db_parent)


def get_conn():
    """Get a database connection with Row factory for dict-like access."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_schema():
    """
    Initialize database schema with automatic migrations.

    This function is idempotent - safe to call multiple times.
    Uses ALTER TABLE for non-destructive column additions.
    """
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    # ===========================================
    # Core Tables
    # ===========================================

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users(
        user_id     INTEGER PRIMARY KEY,
        username    TEXT,
        phone       TEXT,
        joined_at   INTEGER,
        last_seen   INTEGER,
        used        INTEGER DEFAULT 0,
        limit_q     INTEGER DEFAULT 1
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS codes(
        code    TEXT PRIMARY KEY,
        credit  INTEGER NOT NULL,
        created_at INTEGER DEFAULT (strftime('%s','now')),
        expires_at INTEGER DEFAULT NULL,
        uses_remaining INTEGER DEFAULT NULL,
        target_user INTEGER DEFAULT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS user_settings(
        user_id         INTEGER PRIMARY KEY,
        preset          TEXT DEFAULT 'editorial',
        text_style      TEXT DEFAULT 'plain',
        fit_mode        TEXT DEFAULT 'contain_solid',
        gravity         TEXT DEFAULT 'center',
        img_scale       REAL DEFAULT 0.97,
        caption_mode    TEXT DEFAULT 'auto',
        font_name       TEXT DEFAULT 'VazirMatn',
        font_size       INTEGER DEFAULT 36,
        text_align      TEXT DEFAULT 'auto'
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS user_profiles(
        user_id      INTEGER PRIMARY KEY,
        display_name TEXT,
        created_at   INTEGER DEFAULT (strftime('%s','now')),
        updated_at   INTEGER DEFAULT (strftime('%s','now'))
    )
    """)

    con.commit()

    # ===========================================
    # Safe Migrations: user_settings
    # ===========================================
    cur.execute("PRAGMA table_info(user_settings)")
    columns = {row[1] for row in cur.fetchall()}

    migrations = [
        ('font_name', "TEXT DEFAULT 'VazirMatn'"),
        ('font_size', "INTEGER DEFAULT 36"),
        ('text_align', "TEXT DEFAULT 'center'"),
        ('box_color', "TEXT DEFAULT 'olive'"),
        ('box_opacity', "INTEGER DEFAULT 100"),
    ]

    for col_name, col_def in migrations:
        if col_name not in columns:
            logger.info("Migrating user_settings: adding %s column", col_name)
            cur.execute(f"ALTER TABLE user_settings ADD COLUMN {col_name} {col_def}")
            con.commit()

    con.close()

    # ===========================================
    # Codes Table Migrations
    # ===========================================
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute("PRAGMA table_info(codes)")
    code_cols = {r[1] for r in cur.fetchall()}

    code_migrations = [
        ('expires_at', "INTEGER DEFAULT NULL"),
        ('uses_remaining', "INTEGER DEFAULT NULL"),
        ('created_at', "INTEGER DEFAULT (strftime('%s','now'))"),
        ('target_user', "INTEGER DEFAULT NULL"),
    ]

    for col_name, col_def in code_migrations:
        if col_name not in code_cols:
            logger.info("Migrating codes: adding %s column", col_name)
            cur.execute(f"ALTER TABLE codes ADD COLUMN {col_name} {col_def}")

    con.commit()

    # ===========================================
    # Admin & Payment Tables
    # ===========================================
    cur.execute("""
    CREATE TABLE IF NOT EXISTS admin_audit(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        admin_id INTEGER,
        action TEXT,
        target_user INTEGER,
        ts INTEGER DEFAULT (strftime('%s','now'))
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS coupon_uses(
        code TEXT NOT NULL,
        user_id INTEGER NOT NULL,
        ts INTEGER DEFAULT (strftime('%s','now')),
        PRIMARY KEY(code, user_id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS payment_cards(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        card TEXT NOT NULL UNIQUE,
        owner_name TEXT DEFAULT NULL,
        active INTEGER DEFAULT 1,
        added_at INTEGER DEFAULT (strftime('%s','now')),
        added_by INTEGER DEFAULT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS payments(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        username TEXT DEFAULT NULL,
        plan_key TEXT NOT NULL,
        coins INTEGER NOT NULL,
        price_toman INTEGER NOT NULL,
        status TEXT NOT NULL,
        created_at INTEGER DEFAULT (strftime('%s','now')),
        expires_at INTEGER NOT NULL,
        card TEXT DEFAULT NULL,
        card_owner TEXT DEFAULT NULL,
        card_message_id INTEGER DEFAULT NULL,
        receipt_file_id TEXT DEFAULT NULL,
        receipt_at INTEGER DEFAULT NULL,
        approved_by INTEGER DEFAULT NULL,
        approved_at INTEGER DEFAULT NULL
    )
    """)

    con.commit()
    con.close()

    # Initialize discount tables
    try:
        from app.services.discount import init_discount_tables
        init_discount_tables()
    except Exception as e:
        logger.warning("Could not init discount tables: %s", e)


# ===========================================
# User Operations
# ===========================================

def upsert_user(user_id: int, username: str | None = None, phone: str | None = None):
    """Create or update a user record."""
    now = int(time.time())
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("SELECT user_id FROM users WHERE user_id=?", (user_id,))
    row = cur.fetchone()
    if row:
        cur.execute(
            "UPDATE users SET username=COALESCE(?,username), phone=COALESCE(?,phone), last_seen=? WHERE user_id=?",
            (username, phone, now, user_id)
        )
    else:
        cur.execute(
            "INSERT INTO users(user_id, username, phone, joined_at, last_seen, used, limit_q) VALUES(?,?,?,?,?,?,?)",
            (user_id, username, phone, now, now, 0, 0)
        )
    con.commit()
    con.close()


def get_user(user_id: int) -> Optional[Tuple]:
    """Get user data as tuple: (user_id, username, phone, joined_at, last_seen, used, limit_q)."""
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute(
        "SELECT user_id, username, phone, joined_at, last_seen, used, limit_q FROM users WHERE user_id=?",
        (user_id,)
    )
    row = cur.fetchone()
    con.close()
    return row


def set_phone(user_id: int, phone: str):
    """Update user's phone number."""
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    now = int(time.time())
    cur.execute("UPDATE users SET phone=?, last_seen=? WHERE user_id=?", (phone, now, user_id))
    con.commit()
    con.close()


def inc_used(user_id: int, n: int = 1):
    """Increment user's usage count (stories created)."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    now = int(time.time())
    cur.execute("UPDATE users SET used = used + ?, last_seen=? WHERE user_id = ?", (n, now, user_id))
    conn.commit()
    conn.close()


def add_credit(user_id: int, credit: int):
    """Add credit to a user's limit_q (increment)."""
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("UPDATE users SET limit_q = limit_q + ? WHERE user_id = ?", (credit, user_id))
    con.commit()
    con.close()


def set_remaining(user_id: int, remaining: int):
    """
    Allow `remaining` more stories from now.
    Sets limit_q = used + remaining.
    """
    remaining_i = max(0, int(remaining))
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("SELECT used FROM users WHERE user_id=?", (user_id,))
    row = cur.fetchone()
    if not row:
        now = int(time.time())
        cur.execute(
            "INSERT INTO users(user_id, username, phone, joined_at, last_seen, used, limit_q) VALUES(?,?,?,?,?,?,?)",
            (user_id, None, None, now, now, 0, remaining_i),
        )
    else:
        used_i = int(row[0] or 0)
        cur.execute("UPDATE users SET limit_q=? WHERE user_id=?", (used_i + remaining_i, user_id))
    con.commit()
    con.close()


# ===========================================
# User Settings
# ===========================================

def get_settings(user_id: int):
    """Get user settings as tuple."""
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute(
        "SELECT preset, text_style, fit_mode, gravity, img_scale, caption_mode, font_name, font_size, text_align "
        "FROM user_settings WHERE user_id=?",
        (user_id,)
    )
    row = cur.fetchone()
    con.close()
    return row


def get_user_settings(user_id: int) -> dict:
    """Get all user settings as dictionary."""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    cur.execute("SELECT * FROM user_settings WHERE user_id=?", (user_id,))
    row = cur.fetchone()
    con.close()
    if row:
        return dict(row)
    return {
        'user_id': user_id,
        'preset': 'editorial',
        'text_style': 'plain',
        'fit_mode': 'contain_solid',
        'gravity': 'center',
        'img_scale': 0.97,
        'caption_mode': 'auto',
        'font_name': 'VazirMatn',
        'font_size': 36,
        'text_align': 'auto',
        'box_color': 'olive',
        'box_opacity': 100,
    }


def update_user_settings(user_id: int, **kwargs):
    """Update user settings with kwargs."""
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute(
        "INSERT OR IGNORE INTO user_settings(user_id) VALUES(?)",
        (user_id,),
    )

    if kwargs:
        fields = [f"{k}=?" for k in kwargs.keys()]
        vals = list(kwargs.values())
        vals.append(user_id)
        cur.execute(f"UPDATE user_settings SET {', '.join(fields)} WHERE user_id=?", vals)

    con.commit()
    con.close()


def upsert_settings(
    user_id: int,
    preset: str | None = None,
    text_style: str | None = None,
    fit_mode: str | None = None,
    gravity: str | None = None,
    img_scale: float | None = None,
    caption_mode: str | None = None,
    font_name: str | None = None,
    font_size: int | None = None,
    text_align: str | None = None
):
    """Update only provided fields; create row if missing."""
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute(
        "INSERT OR IGNORE INTO user_settings(user_id) VALUES(?)",
        (user_id,),
    )

    fields = []
    vals = []
    if preset is not None:
        fields.append("preset=?")
        vals.append(preset)
    if text_style is not None:
        fields.append("text_style=?")
        vals.append(text_style)
    if fit_mode is not None:
        fields.append("fit_mode=?")
        vals.append(fit_mode)
    if gravity is not None:
        fields.append("gravity=?")
        vals.append(gravity)
    if img_scale is not None:
        fields.append("img_scale=?")
        vals.append(float(img_scale))
    if caption_mode is not None:
        fields.append("caption_mode=?")
        vals.append(caption_mode)
    if font_name is not None:
        fields.append("font_name=?")
        vals.append(font_name)
    if font_size is not None:
        fs = max(24, min(72, int(font_size or 36)))
        fields.append("font_size=?")
        vals.append(fs)
    if text_align is not None and text_align in ('left', 'center', 'right', 'auto'):
        fields.append("text_align=?")
        vals.append(text_align)

    if fields:
        vals.append(user_id)
        cur.execute(f"UPDATE user_settings SET {', '.join(fields)} WHERE user_id=?", tuple(vals))

    con.commit()
    con.close()


def get_box_settings(user_id: int) -> dict:
    """Get custom box settings for user."""
    settings = get_user_settings(user_id)
    return {
        'box_color': settings.get('box_color', 'olive'),
        'box_opacity': settings.get('box_opacity', 100),
    }


# ===========================================
# User Profiles
# ===========================================

def set_display_name(user_id: int, display_name: str | None) -> bool:
    """Set user's display name / shop name."""
    name = (display_name or "").strip()
    if not name:
        return False
    now = int(time.time())
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute(
        "INSERT INTO user_profiles(user_id, display_name, created_at, updated_at) VALUES(?,?,?,?) "
        "ON CONFLICT(user_id) DO UPDATE SET display_name=excluded.display_name, updated_at=excluded.updated_at",
        (int(user_id), name, now, now),
    )
    con.commit()
    con.close()
    return True


def get_display_name(user_id: int) -> str | None:
    """Get user's display name."""
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("SELECT display_name FROM user_profiles WHERE user_id=?", (int(user_id),))
    row = cur.fetchone()
    con.close()
    if not row:
        return None
    return (row[0] or "").strip() or None


# ===========================================
# Coupon/Code System
# ===========================================

def redeem(code: str, user_id: int) -> int:
    """
    Redeem a code and add credit to user's limit_q.

    Returns: credit amount added (or 0 if invalid/expired/already used).
    """
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    try:
        con.execute("BEGIN")

        cur.execute(
            "SELECT credit, expires_at, uses_remaining, target_user FROM codes WHERE code=?",
            (code,),
        )
        row = cur.fetchone()
        if not row:
            con.rollback()
            con.close()
            return 0

        credit, expires_at, uses_remaining, target_user = row
        now = int(time.time())

        # Validation
        if expires_at and now > int(expires_at):
            con.rollback()
            con.close()
            return 0
        if target_user is not None and int(target_user) != int(user_id):
            con.rollback()
            con.close()
            return 0
        # DEMO: Additional validation logic removed (usage limits, user targeting)

        # Enforce: each user can redeem each code only once
        try:
            cur.execute(
                "INSERT INTO coupon_uses(code, user_id, ts) VALUES(?,?,?)",
                (code, int(user_id), now),
            )
        except Exception:
            con.rollback()
            con.close()
            return 0

        # DEMO: Credit application and uses_remaining decrement removed
        # Production version atomically updates user credit and code usage

        con.commit()
        con.close()
        return 0  # DEMO: Always returns 0 - actual credit logic removed
    except Exception:
        try:
            con.rollback()
        except Exception:
            pass
        con.close()
        return 0


def add_code(
    code: str,
    credit: int,
    expires_at: int | None = None,
    uses: int | None = None,
    target_user: int | None = None,
) -> bool:
    """Add a code/coupon with optional expiry, uses remaining, and target user."""
    con = sqlite3.connect(DB_PATH)
    try:
        cur = con.cursor()
        cur.execute(
            "INSERT INTO codes(code, credit, created_at, expires_at, uses_remaining, target_user) VALUES(?,?,?,?,?,?)",
            (
                code,
                int(credit),
                int(time.time()),
                int(expires_at) if expires_at else None,
                int(uses) if uses is not None else None,
                int(target_user) if target_user is not None else None,
            ),
        )
        con.commit()
        return True
    except Exception:
        return False
    finally:
        con.close()


# ===========================================
# Admin Operations
# ===========================================

def log_admin_action(admin_id: int, action: str, target_user: int | None = None):
    """Log an admin action for audit purposes."""
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute(
        "INSERT INTO admin_audit(admin_id, action, target_user) VALUES(?,?,?)",
        (admin_id, action, target_user)
    )
    con.commit()
    con.close()


def get_all_users(limit: int = 200):
    """Return list of users with display names."""
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute(
        """
        SELECT u.user_id, u.username, u.phone, u.joined_at, u.last_seen, u.used, u.limit_q,
               COALESCE(p.display_name, '') AS display_name
        FROM users u
        LEFT JOIN user_profiles p ON p.user_id = u.user_id
        ORDER BY u.joined_at DESC
        LIMIT ?
        """,
        (limit,),
    )
    rows = cur.fetchall()
    con.close()
    return rows


def get_all_user_ids() -> list[int]:
    """Return all user IDs for broadcast messaging."""
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("SELECT user_id FROM users")
    rows = cur.fetchall()
    con.close()
    return [int(r[0]) for r in rows]


def find_users(query: str, limit: int = 200):
    """Search users by id (exact) or username (partial)."""
    q = (query or "").strip()
    if not q:
        return []

    if q.startswith("@"):
        q = q[1:].strip()

    q_no_spaces = q.replace(" ", "")
    if q_no_spaces.isdigit():
        q = q_no_spaces

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    params = []
    sql = "SELECT user_id, username, phone, joined_at, last_seen, used, limit_q FROM users"
    where = []

    if q.isdigit():
        where.append("user_id = ?")
        params.append(int(q))

    where.append("LOWER(username) LIKE ?")
    params.append(f"%{q.lower()}%")
    sql = sql + " WHERE " + " OR ".join(where) + " ORDER BY joined_at DESC LIMIT ?"
    params.append(limit)
    cur.execute(sql, tuple(params))
    rows = cur.fetchall()
    con.close()
    return rows


# ===========================================
# Payment Operations
# ===========================================

def normalize_card(text: str) -> str:
    """Normalize card number (remove spaces)."""
    return (text or "").strip().replace(" ", "")


def add_payment_card(card: str, owner_name: str | None = None, *, added_by: int | None = None) -> bool:
    """Add a new payment card."""
    c = normalize_card(card)
    if not c:
        return False
    owner = (owner_name or "").strip() or None
    con = sqlite3.connect(DB_PATH)
    try:
        cur = con.cursor()
        cur.execute(
            "INSERT OR IGNORE INTO payment_cards(card, owner_name, active, added_by) VALUES(?, ?, 1, ?)",
            (c, owner, added_by),
        )
        con.commit()
        return cur.rowcount > 0
    finally:
        con.close()


def list_payment_cards(active_only: bool = True):
    """List payment cards."""
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    if active_only:
        cur.execute("SELECT id, card, owner_name, active, added_at, added_by FROM payment_cards WHERE active=1 ORDER BY id DESC")
    else:
        cur.execute("SELECT id, card, owner_name, active, added_at, added_by FROM payment_cards ORDER BY id DESC")
    rows = cur.fetchall()
    con.close()
    return rows


def pick_random_payment_card() -> tuple[str, str | None] | None:
    """Pick a random active payment card."""
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("SELECT card, owner_name FROM payment_cards WHERE active=1 ORDER BY RANDOM() LIMIT 1")
    row = cur.fetchone()
    con.close()
    return (row[0], row[1]) if row else None


def create_payment(
    user_id: int,
    username: str | None,
    plan_key: str,
    coins: int,
    price_toman: int,
    *,
    ttl_seconds: int = 1800,
) -> int:
    """Create a new payment record."""
    now = int(time.time())
    expires_at = now + int(ttl_seconds)
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute(
        "INSERT INTO payments(user_id, username, plan_key, coins, price_toman, status, created_at, expires_at) VALUES(?,?,?,?,?,?,?,?)",
        (int(user_id), username, str(plan_key), int(coins), int(price_toman), "pending", now, expires_at),
    )
    pid = int(cur.lastrowid)
    con.commit()
    con.close()
    return pid


def get_payment(payment_id: int):
    """Get payment record by ID."""
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute(
        "SELECT id, user_id, username, plan_key, coins, price_toman, status, created_at, expires_at, card, card_owner, card_message_id, receipt_file_id, receipt_at, approved_by, approved_at "
        "FROM payments WHERE id=?",
        (int(payment_id),),
    )
    row = cur.fetchone()
    con.close()
    return row


def approve_payment(payment_id: int, admin_id: int) -> tuple[bool, int | None, int | None, str | None]:
    """
    Approve a payment and credit coins.

    Returns: (ok, user_id, coins, error)
    """
    now = int(time.time())
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    try:
        con.execute("BEGIN")
        cur.execute("SELECT user_id, coins, status, expires_at FROM payments WHERE id=?", (int(payment_id),))
        row = cur.fetchone()
        if not row:
            con.rollback()
            con.close()
            return (False, None, None, "not_found")

        user_id, coins, status, expires_at = row
        if status == "approved":
            con.rollback()
            con.close()
            return (False, int(user_id), int(coins), "already_approved")
        if status not in ("pending", "receipt_submitted"):
            con.rollback()
            con.close()
            return (False, int(user_id), int(coins), "not_approvable")

        cur.execute(
            "UPDATE payments SET status='approved', approved_by=?, approved_at=? WHERE id=?",
            (int(admin_id), now, int(payment_id)),
        )
        cur.execute(
            "UPDATE users SET limit_q = limit_q + ? WHERE user_id = ?",
            (int(coins), int(user_id)),
        )
        con.commit()
        con.close()
        return (True, int(user_id), int(coins), None)
    except Exception:
        try:
            con.rollback()
        except Exception:
            pass
        con.close()
        return (False, None, None, "exception")
