"""
Discount Code Management System

This module provides a complete discount code system with:
- Multiple discount types (percent/fixed)
- User targeting (global or user-specific codes)
- Usage limits and expiration
- Comprehensive validation
- Usage tracking and statistics

Author: Sajjad Mazaherizaveh
"""
from datetime import datetime
from typing import Optional, Tuple, List, Dict, Any
import sqlite3

from app.db import get_conn


# ─────────────────────────────────────────────────────────────
# Schema
# ─────────────────────────────────────────────────────────────
DISCOUNT_SCHEMA = """
CREATE TABLE IF NOT EXISTS discount_codes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    discount_type TEXT NOT NULL CHECK(discount_type IN ('percent', 'fixed')),
    discount_value REAL NOT NULL,
    min_purchase REAL DEFAULT 0,
    max_uses INTEGER DEFAULT NULL,
    used_count INTEGER DEFAULT 0,
    user_id INTEGER DEFAULT NULL,
    expires_at TEXT DEFAULT NULL,
    is_active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    description TEXT DEFAULT NULL
);

CREATE TABLE IF NOT EXISTS discount_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    order_amount REAL DEFAULT 0,
    discount_amount REAL DEFAULT 0,
    used_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (code_id) REFERENCES discount_codes(id)
);

CREATE INDEX IF NOT EXISTS idx_discount_code ON discount_codes(code);
CREATE INDEX IF NOT EXISTS idx_discount_user ON discount_codes(user_id);
CREATE INDEX IF NOT EXISTS idx_usage_user ON discount_usage(user_id);
"""


def init_discount_tables():
    """Initialize discount tables if they don't exist."""
    conn = get_conn()
    conn.executescript(DISCOUNT_SCHEMA)
    conn.commit()


# ─────────────────────────────────────────────────────────────
# CRUD Operations
# ─────────────────────────────────────────────────────────────

def create_discount_code(
    code: str,
    discount_type: str,  # 'percent' or 'fixed'
    discount_value: float,
    min_purchase: float = 0,
    max_uses: Optional[int] = None,
    user_id: Optional[int] = None,
    expires_at: Optional[str] = None,
    description: Optional[str] = None
) -> Tuple[bool, str]:
    """
    Create a new discount code.

    Args:
        code: Unique discount code string
        discount_type: 'percent' for percentage, 'fixed' for fixed amount
        discount_value: Discount amount (percentage 0-100 or fixed amount)
        min_purchase: Minimum purchase amount required
        max_uses: Maximum number of uses (None = unlimited)
        user_id: Target specific user (None = available to all)
        expires_at: Expiration date in ISO format
        description: Optional description

    Returns:
        (success, message)
    """
    # Validation
    code = code.strip().upper()
    if not code:
        return False, "Discount code cannot be empty"

    if discount_type not in ('percent', 'fixed'):
        return False, "Discount type must be 'percent' or 'fixed'"

    if discount_value <= 0:
        return False, "Discount value must be greater than zero"

    if discount_type == 'percent' and discount_value > 100:
        return False, "Percent discount cannot exceed 100"

    conn = get_conn()
    try:
        conn.execute("""
            INSERT INTO discount_codes
            (code, discount_type, discount_value, min_purchase, max_uses, user_id, expires_at, description)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (code, discount_type, discount_value, min_purchase, max_uses, user_id, expires_at, description))
        conn.commit()
        return True, f"Discount code {code} created successfully"
    except sqlite3.IntegrityError:
        return False, f"Discount code {code} already exists"


def get_discount_code(code: str) -> Optional[Dict[str, Any]]:
    """Retrieve discount code information."""
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM discount_codes WHERE code = ?",
        (code.strip().upper(),)
    ).fetchone()

    if not row:
        return None

    return dict(row)


def get_all_discount_codes(active_only: bool = False) -> List[Dict[str, Any]]:
    """Get all discount codes, optionally filtering active ones only."""
    conn = get_conn()
    if active_only:
        rows = conn.execute(
            "SELECT * FROM discount_codes WHERE is_active = 1 ORDER BY created_at DESC"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM discount_codes ORDER BY created_at DESC"
        ).fetchall()

    return [dict(row) for row in rows]


def update_discount_code(
    code: str,
    **kwargs
) -> Tuple[bool, str]:
    """Update discount code fields."""
    allowed_fields = {
        'discount_type', 'discount_value', 'min_purchase',
        'max_uses', 'user_id', 'expires_at', 'is_active', 'description'
    }

    updates = {k: v for k, v in kwargs.items() if k in allowed_fields}
    if not updates:
        return False, "No valid fields to update"

    set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
    values = list(updates.values()) + [code.strip().upper()]

    conn = get_conn()
    cursor = conn.execute(
        f"UPDATE discount_codes SET {set_clause} WHERE code = ?",
        values
    )
    conn.commit()

    if cursor.rowcount == 0:
        return False, "Discount code not found"

    return True, "Discount code updated"


def delete_discount_code(code: str) -> Tuple[bool, str]:
    """Delete a discount code."""
    conn = get_conn()
    cursor = conn.execute(
        "DELETE FROM discount_codes WHERE code = ?",
        (code.strip().upper(),)
    )
    conn.commit()

    if cursor.rowcount == 0:
        return False, "Discount code not found"

    return True, "Discount code deleted"


def toggle_discount_code(code: str) -> Tuple[bool, str]:
    """Toggle discount code active status."""
    conn = get_conn()

    row = conn.execute(
        "SELECT is_active FROM discount_codes WHERE code = ?",
        (code.strip().upper(),)
    ).fetchone()

    if not row:
        return False, "Discount code not found"

    new_status = 0 if row['is_active'] else 1
    conn.execute(
        "UPDATE discount_codes SET is_active = ? WHERE code = ?",
        (new_status, code.strip().upper())
    )
    conn.commit()

    status_text = "activated" if new_status else "deactivated"
    return True, f"Discount code {status_text}"


# ─────────────────────────────────────────────────────────────
# Validation & Apply
# ─────────────────────────────────────────────────────────────

def validate_discount_code(
    code: str,
    user_id: int,
    purchase_amount: float = 0
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """
    Validate a discount code for a specific user and purchase.

    Checks:
    - Code exists
    - Code is active
    - Code hasn't expired
    - Code is for this user (if targeted)
    - Usage limit not exceeded
    - Minimum purchase met
    - User hasn't used this code before

    Returns:
        (is_valid, message, discount_info)
    """
    code = code.strip().upper()
    discount = get_discount_code(code)

    if not discount:
        return False, "Discount code not found", None

    # Check active status
    if not discount['is_active']:
        return False, "This discount code is inactive", None

    # Check expiration
    if discount['expires_at']:
        try:
            expires = datetime.fromisoformat(discount['expires_at'])
            if datetime.now() > expires:
                return False, "This discount code has expired", None
        except ValueError:
            pass

    # Check user targeting
    if discount['user_id'] and discount['user_id'] != user_id:
        return False, "This discount code is not for you", None

    # Check usage limit
    if discount['max_uses'] and discount['used_count'] >= discount['max_uses']:
        return False, "This discount code has reached its usage limit", None

    # Check minimum purchase
    if purchase_amount < discount['min_purchase']:
        return False, f"Minimum purchase required: {int(discount['min_purchase']):,}", None

    # Check if user already used this code
    conn = get_conn()
    used = conn.execute(
        "SELECT 1 FROM discount_usage WHERE code_id = ? AND user_id = ?",
        (discount['id'], user_id)
    ).fetchone()

    if used:
        return False, "You have already used this discount code", None

    return True, "Discount code is valid", discount


def calculate_discount(
    discount_info: Dict[str, Any],
    purchase_amount: float
) -> float:
    """Calculate the discount amount based on type."""
    if discount_info['discount_type'] == 'percent':
        return purchase_amount * (discount_info['discount_value'] / 100)
    else:  # fixed
        return min(discount_info['discount_value'], purchase_amount)


def apply_discount_code(
    code: str,
    user_id: int,
    purchase_amount: float
) -> Tuple[bool, str, float]:
    """
    Apply a discount code to a purchase.

    Records usage and increments the usage counter.

    Returns:
        (success, message, discount_amount)
    """
    is_valid, message, discount_info = validate_discount_code(code, user_id, purchase_amount)

    if not is_valid:
        return False, message, 0

    discount_amount = calculate_discount(discount_info, purchase_amount)

    # Record usage
    conn = get_conn()
    conn.execute("""
        INSERT INTO discount_usage (code_id, user_id, order_amount, discount_amount)
        VALUES (?, ?, ?, ?)
    """, (discount_info['id'], user_id, purchase_amount, discount_amount))

    # Increment counter
    conn.execute(
        "UPDATE discount_codes SET used_count = used_count + 1 WHERE id = ?",
        (discount_info['id'],)
    )
    conn.commit()

    if discount_info['discount_type'] == 'percent':
        return True, f"{int(discount_info['discount_value'])}% discount applied", discount_amount
    else:
        return True, f"{int(discount_amount):,} discount applied", discount_amount


def get_user_discount_history(user_id: int) -> List[Dict[str, Any]]:
    """Get user's discount usage history."""
    conn = get_conn()
    rows = conn.execute("""
        SELECT du.*, dc.code, dc.discount_type, dc.discount_value
        FROM discount_usage du
        JOIN discount_codes dc ON du.code_id = dc.id
        WHERE du.user_id = ?
        ORDER BY du.used_at DESC
    """, (user_id,)).fetchall()

    return [dict(row) for row in rows]


def get_discount_stats(code: str) -> Optional[Dict[str, Any]]:
    """Get usage statistics for a discount code."""
    discount = get_discount_code(code)
    if not discount:
        return None

    conn = get_conn()
    stats = conn.execute("""
        SELECT
            COUNT(*) as total_uses,
            SUM(order_amount) as total_orders,
            SUM(discount_amount) as total_discounts,
            AVG(discount_amount) as avg_discount
        FROM discount_usage
        WHERE code_id = ?
    """, (discount['id'],)).fetchone()

    return {
        **discount,
        'stats': dict(stats) if stats else {}
    }
