# ModaMaker Architecture Documentation

## System Overview

ModaMaker is a **production Telegram bot** designed for generating Instagram stories. This document provides deep technical insights into the system architecture, design patterns, and implementation details.

---

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Telegram Cloud                           │
└─────────────────────────┬───────────────────────────────────────┘
                          │ Bot API (HTTPS Long Polling)
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                      ModaMaker Server                           │
│  ┌──────────────────┐    ┌──────────────────┐                  │
│  │   User Bot       │    │   Admin Bot      │                  │
│  │   (aiogram)      │    │   (aiogram)      │                  │
│  └────────┬─────────┘    └────────┬─────────┘                  │
│           │                       │                             │
│           └───────────┬───────────┘                             │
│                       ▼                                         │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                    Handler Layer                         │   │
│  │  start.py │ story.py │ billing.py │ admin.py │ ...      │   │
│  └─────────────────────────┬───────────────────────────────┘   │
│                            ▼                                    │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                   Service Layer                          │   │
│  │        story_engine.py  │  discount.py                   │   │
│  └─────────────────────────┬───────────────────────────────┘   │
│                            ▼                                    │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                   Data Access Layer                      │   │
│  │                       db.py                              │   │
│  └─────────────────────────┬───────────────────────────────┘   │
│                            ▼                                    │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                    SQLite Database                       │   │
│  │                   modamaker.db                           │   │
│  └─────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

---

## Dual-Bot Architecture

### Why Two Bots?

The system operates two separate Telegram bots:

| Bot | Token | Purpose |
|-----|-------|---------|
| **User Bot** | `BOT_TOKEN` | User-facing: story generation, purchases, profile |
| **Admin Bot** | `ADMIN_BOT_TOKEN` | Admin-only: user management, payments, broadcasts |

**Benefits:**
1. **Security** — Admin commands are completely isolated
2. **Rate Limits** — Separate rate limit pools for user and admin operations
3. **Clarity** — Clear separation of concerns
4. **Notifications** — Admin bot can push alerts without affecting user experience

### Implementation

```python
# main.py
async def main():
    ensure_schema()

    # User bot setup
    bot = Bot(BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(start.router)
    dp.include_router(story.router)
    dp.include_router(billing.router)
    # ... more user routers

    tasks = [asyncio.create_task(dp.start_polling(bot))]

    # Admin bot (optional, if token configured)
    if ADMIN_BOT_TOKEN:
        admin_bot = Bot(ADMIN_BOT_TOKEN)
        admin_dp = Dispatcher(storage=MemoryStorage())
        admin_dp.include_router(admin.router)
        tasks.append(asyncio.create_task(admin_dp.start_polling(admin_bot)))

    await asyncio.gather(*tasks)
```

---

## Story Generation Pipeline

### Flow Diagram

```
User sends album (1-4 photos)
            │
            ▼
┌─────────────────────────┐
│   Album Batching        │  ← Waits 2s for all photos in media_group
│   (async timer)         │
└───────────┬─────────────┘
            ▼
┌─────────────────────────┐
│   Credit Check          │  ← Validates user has coins
└───────────┬─────────────┘
            ▼
┌─────────────────────────┐
│   Download Images       │  ← Downloads to temp directory
└───────────┬─────────────┘
            ▼
┌─────────────────────────┐
│   Brand Detection       │  ← Extracts hashtags, finds logo
└───────────┬─────────────┘
            ▼
┌─────────────────────────┐
│   Story Engine          │
│   ├─ Background trim    │
│   ├─ Image composition  │
│   ├─ Caption rendering  │
│   ├─ Emoji rendering    │
│   └─ Logo overlay       │
└───────────┬─────────────┘
            ▼
┌─────────────────────────┐
│   Send Preview          │  ← With inline keyboard for adjustments
└───────────┬─────────────┘
            ▼
┌─────────────────────────┐
│   User Adjustments      │  ← Real-time regeneration
│   (preset, font, etc.)  │
└───────────┬─────────────┘
            ▼
┌─────────────────────────┐
│   Download/Share        │  ← Final export
└─────────────────────────┘
```

### Album Batching Strategy

Telegram sends media group photos as separate messages. We use async timers:

```python
@dataclass
class AlbumBatch:
    albums: List[Draft] = field(default_factory=list)
    timer: asyncio.Task | None = None
    last_media_group_id: str | None = None

async def finalize_batch_after_pause(key, chat_id, bot):
    await asyncio.sleep(2.0)  # Wait for all photos
    batch = album_batches.get(key)
    if batch and batch.albums:
        await process_batch_albums(chat_id, key[1], batch, bot)
```

---

## Image Composition Engine

### Core Algorithm

The `story_engine.py` implements sophisticated image composition:

#### 1. Background Detection & Trimming

```python
def _trim_uniform_bg(im: Image, threshold=18, pad=8, min_dim_ratio=0.55):
    """
    Detects uniform studio backgrounds and crops to product.

    Algorithm:
    1. Sample corners (18x18 px each) to estimate background color
    2. Create difference image against solid background
    3. Threshold and find bounding box
    4. Crop with padding, respecting minimum dimension ratio
    """
    src = im.convert("RGB")
    bg = _sample_image_bg(src)  # Median of corner samples
    bg_img = Image.new("RGB", src.size, bg)
    diff = ImageChops.difference(src, bg_img).convert("L")
    diff = diff.point(lambda p: 255 if p > threshold else 0)
    bbox = diff.getbbox()
    # ... crop with constraints
```

#### 2. Layout Presets

```python
PRESETS = {
    "luxury_clean": {
        "layout": "luxury",
        "fit_mode": "contain_blur",
        "text_style": "white_card",
        "img_scale": 0.96,
    },
    "editorial": {
        "layout": "editorial",
        "fit_mode": "contain_blur",
        "text_style": "white_card",
        "img_scale": 0.94,
    },
    # ... more presets
}
```

#### 3. RTL Text Rendering

```python
def shape_text_if_rtl(s: str) -> str:
    """
    Applies Arabic reshaping and BiDi algorithm for Persian/Arabic.

    Required because:
    - PIL doesn't natively support RTL
    - Arabic letters have contextual forms (initial/medial/final)
    """
    if any("\u0600" <= ch <= "\u06FF" for ch in s):
        return get_display(arabic_reshaper.reshape(s))
    return s
```

#### 4. Emoji Rendering (Twemoji)

```python
def ensure_twemoji_png(emoji: str) -> Optional[str]:
    """
    Downloads Twemoji PNG from CDN with local caching.

    Why:
    - PIL can't render emoji natively
    - Twemoji provides high-quality 72x72 PNGs
    - Caching prevents repeated downloads
    """
    seq = "-".join(f"{ord(ch):x}" for ch in emoji)
    cache_dir = os.path.join(tempfile.gettempdir(), "twemoji_cache")
    out_path = os.path.join(cache_dir, f"{seq}.png")

    if os.path.exists(out_path):
        return out_path

    # Download from CDN...
```

---

## Database Design

### Schema Philosophy

- **Auto-migrations** — New columns added automatically via `PRAGMA table_info`
- **Soft schema** — `INSERT OR IGNORE` pattern for upserts
- **No ORM** — Direct SQLite for simplicity and performance

### Core Tables

```sql
-- Users with credit system
CREATE TABLE users(
    user_id     INTEGER PRIMARY KEY,
    username    TEXT,
    phone       TEXT,
    joined_at   INTEGER,
    last_seen   INTEGER,
    used        INTEGER DEFAULT 0,    -- Stories created
    limit_q     INTEGER DEFAULT 1     -- Credit limit
);

-- User preferences (auto-created on first use)
CREATE TABLE user_settings(
    user_id         INTEGER PRIMARY KEY,
    preset          TEXT DEFAULT 'editorial',
    text_style      TEXT DEFAULT 'plain',
    fit_mode        TEXT DEFAULT 'contain_solid',
    font_name       TEXT DEFAULT 'VazirMatn',
    font_size       INTEGER DEFAULT 36,
    text_align      TEXT DEFAULT 'auto',
    box_color       TEXT DEFAULT 'olive',
    box_opacity     INTEGER DEFAULT 100
);

-- Discount codes with flexible targeting
CREATE TABLE discount_codes(
    id INTEGER PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    discount_type TEXT CHECK(discount_type IN ('percent', 'fixed')),
    discount_value REAL NOT NULL,
    min_purchase REAL DEFAULT 0,
    max_uses INTEGER DEFAULT NULL,      -- NULL = unlimited
    used_count INTEGER DEFAULT 0,
    user_id INTEGER DEFAULT NULL,       -- NULL = anyone, else targeted
    expires_at TEXT DEFAULT NULL,
    is_active INTEGER DEFAULT 1
);
```

### Migration Pattern

```python
def ensure_schema():
    # Create tables if not exist
    cur.execute("CREATE TABLE IF NOT EXISTS ...")

    # Check for missing columns
    cur.execute("PRAGMA table_info(user_settings)")
    columns = {row[1] for row in cur.fetchall()}

    # Add missing columns (non-destructive)
    if 'font_name' not in columns:
        cur.execute("ALTER TABLE user_settings ADD COLUMN font_name TEXT DEFAULT 'VazirMatn'")
```

---

## Payment Flow

### State Machine

```
┌─────────────┐
│  Plan       │ User selects plan
│  Selection  │
└──────┬──────┘
       ▼
┌─────────────┐
│  Discount   │ Optional: apply coupon
│  Code       │
└──────┬──────┘
       ▼
┌─────────────┐
│  Card       │ Show payment card (30 min TTL)
│  Display    │
└──────┬──────┘
       ▼
┌─────────────┐
│  Receipt    │ User uploads payment receipt
│  Upload     │
└──────┬──────┘
       ▼
┌─────────────┐
│  Admin      │ Admin approves/rejects via Admin Bot
│  Review     │
└──────┬──────┘
       ▼
┌─────────────┐
│  Credit     │ Auto-credit coins on approval
│  Applied    │
└─────────────┘
```

### Auto-Expiration

```python
async def _delete_card_message_later(bot, chat_id, message_id, payment_id, expires_at):
    """Background task that auto-deletes card message after TTL."""
    delay = max(0, expires_at - time.time())
    await asyncio.sleep(delay)
    await bot.delete_message(chat_id, message_id)
    expire_payment(payment_id)
```

---

## Security Considerations

### Implemented

- **Admin isolation** — Separate bot token
- **User targeting** — Discount codes can be user-specific
- **Payment verification** — Manual admin review
- **Audit logging** — All admin actions logged
- **Input validation** — Hex color validation, file type checks

### Production Additions (not in demo)

- Rate limiting per user
- Bot token rotation capability
- Abuse detection patterns
- IP-based restrictions for admin bot

---

## Performance Characteristics

| Operation | Typical Time |
|-----------|--------------|
| Single story generation | 2-5 seconds |
| Album batch (4 images) | 5-10 seconds |
| Database query | <10ms |
| Twemoji cache hit | <1ms |
| Twemoji cache miss | 200-500ms |

### Optimization Techniques

1. **Lazy font loading** — Fonts loaded once per process
2. **Twemoji caching** — Local filesystem cache
3. **Connection reuse** — Single Bot instances for notifications
4. **Async I/O** — All Telegram operations are async

---

## Scalability Path

Current architecture is optimized for single-server deployment. For scaling:

| Component | Current | Scaled |
|-----------|---------|--------|
| Database | SQLite | PostgreSQL |
| Session Storage | Memory | Redis |
| Image Processing | Local | Celery workers |
| Hosting | Single VPS | Kubernetes |

---

## Code Quality Metrics

| Metric | Value |
|--------|-------|
| Total Python LOC | ~5,000 |
| Largest module | `story_engine.py` (800+ lines) |
| Test coverage | Manual testing (production use) |
| Type hints | Partial (Python 3.10+ syntax) |
| Docstrings | Persian + English |

---

## Lessons Learned

1. **RTL is hard** — Arabic reshaping requires external libraries; PIL has no native support
2. **Telegram quirks** — Media groups arrive as separate messages; need batching
3. **Dual-bot worth it** — Separation of concerns pays off at scale
4. **SQLite migrations** — `ALTER TABLE ADD COLUMN` is your friend
5. **Emoji complexity** — Can't render natively; Twemoji CDN is the solution

---

*This document describes the production architecture. Some features are simplified or removed in the demo repository.*
