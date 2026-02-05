# ModaMaker - Instagram Story Generator

<div align="center">

![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)
![Aiogram](https://img.shields.io/badge/Aiogram-3.7-green.svg)
![License](https://img.shields.io/badge/License-Proprietary-red.svg)
![Status](https://img.shields.io/badge/Status-Production-brightgreen.svg)

**A production-ready Telegram bot that generates professional Instagram stories for e-commerce businesses using advanced image composition algorithms.**

[Features](#features) • [Architecture](#architecture) • [Tech Stack](#tech-stack) • [Screenshots](#screenshots) • [Demo](#demo)

</div>

---

## Overview

ModaMaker is a **commercial SaaS product** that helps online shops and e-commerce businesses create professional Instagram stories in seconds. Users simply send product photos via Telegram, and the engine automatically:

- Detects optimal image composition
- Applies brand-aware styling
- Renders RTL/LTR text with proper shaping
- Generates story-ready 1080×1920 images

> **Note:** This repository contains a **demo/showcase version** with sensitive business logic and credentials removed. The full production system includes additional features like payment processing and advanced analytics.

---

## Features

### Core Features
- **Multi-Image Composition** — Intelligently arranges 1-4 product photos
- **Smart Background Detection** — Auto-trims uniform backgrounds for cleaner layouts
- **RTL Text Support** — Full Persian/Arabic text rendering with proper reshaping
- **Emoji Rendering** — Twemoji integration with caching system
- **Brand Logo Detection** — Automatically detects hashtags and overlays brand logos

### User Experience
- **Live Preview** — Real-time style adjustments via inline keyboards
- **Multiple Presets** — Luxury, Editorial, Minimal, Sale layouts
- **Custom Box Styles** — Configurable caption boxes with colors and opacity
- **Font Selection** — 20+ Persian and Latin fonts included

### Business Features
- **Dual-Bot Architecture** — Separate user and admin bots for security
- **Credit System** — Monetization via "ModaCoin" virtual currency
- **Discount Codes** — Flexible coupon system (percentage/fixed, expiry, user-targeted)
- **Payment Integration** — Card-to-card payment flow with receipt verification
- **Admin Dashboard** — User management, broadcasting, audit logs

---

## Architecture

```
modamaker/
├── main.py                 # Application entry point (dual-bot startup)
├── app/
│   ├── config.py           # Environment-based configuration
│   ├── db.py               # SQLite DAL with auto-migrations
│   ├── keyboards.py        # Telegram keyboard builders
│   ├── handlers/
│   │   ├── start.py        # Onboarding & registration flow
│   │   ├── story.py        # Core story generation handler
│   │   ├── profile.py      # User profile & style settings
│   │   ├── billing.py      # Payment & top-up flow
│   │   ├── admin.py        # Admin panel (1400+ lines)
│   │   ├── box_style.py    # Custom caption box configurator
│   │   └── discount*.py    # Discount code handlers
│   └── services/
│       ├── story_engine.py # Image composition engine (800+ lines)
│       └── discount.py     # Discount validation & application
├── assets/
│   ├── fonts/              # Persian & Latin font collection
│   ├── logos/              # Brand logo assets
│   └── brands.json         # Brand hashtag mappings
└── docs/
    └── ARCHITECTURE.md     # Detailed technical documentation
```

### Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| **Dual-Bot Architecture** | Separates user-facing bot from admin operations for security and rate limit management |
| **SQLite + Auto-Migration** | Zero-config deployment with automatic schema evolution |
| **In-Memory Session Storage** | Simplified deployment; production can swap to Redis |
| **Async Album Batching** | Handles Telegram's media group delivery with smart timers |

For detailed architecture documentation, see [ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Tech Stack

| Category | Technology |
|----------|------------|
| **Language** | Python 3.10+ |
| **Bot Framework** | Aiogram 3.7 (async) |
| **Image Processing** | Pillow (PIL) |
| **RTL Support** | arabic-reshaper, python-bidi |
| **Database** | SQLite3 (with Row factory) |
| **Configuration** | python-dotenv |
| **HTTP Client** | requests (for Twemoji CDN) |

---

## Story Engine Highlights

The `story_engine.py` module (~800 lines) is the heart of this project:

```python
# Automatic background trimming for studio shots
def _trim_uniform_bg(im: Image, threshold=18, pad=8) -> Image:
    """Detects and crops uniform backgrounds to maximize product visibility."""

# Smart text alignment detection
def detect_text_align(text: str) -> str:
    """Returns 'right' for Persian, 'left' for English, 'center' for mixed."""

# Brand logo detection from hashtags
def detect_brand_logo_from_caption(caption: str) -> Tuple[str, str, str]:
    """Extracts brand hashtags, returns logo path and cleaned caption."""
```

### Composition Presets

| Preset | Use Case | Style |
|--------|----------|-------|
| `luxury_clean` | High-end products | Blurred background, white cards |
| `editorial` | Fashion/lifestyle | Magazine-style layout |
| `sale_price` | Discounts/offers | Bold pricing, cover images |
| `minimal` | Clean aesthetic | Solid backgrounds, no overlays |

---

## Database Schema

The application uses SQLite with automatic migrations:

```sql
-- Core tables
users(user_id, username, phone, joined_at, used, limit_q)
user_settings(user_id, preset, font_name, font_size, text_align, box_color, ...)
user_profiles(user_id, display_name)

-- Monetization
codes(code, credit, expires_at, uses_remaining, target_user)
payments(user_id, plan_key, coins, price, status, receipt_file_id, ...)
discount_codes(code, discount_type, discount_value, max_uses, ...)

-- Admin
admin_audit(admin_id, action, target_user, ts)
payment_cards(card, owner_name, active)
```

---

## What's Not Included (Production Features)

This demo excludes:

- Bot tokens and credentials
- Real payment card numbers
- Production brand logo assets
- Customer data and analytics
- Some advanced admin features
- Rate limiting and abuse prevention logic

---

## Skills Demonstrated

This project showcases proficiency in:

- **Python** — Async programming, type hints, dataclasses
- **Telegram Bot Development** — FSM, inline keyboards, media handling
- **Image Processing** — PIL composition, text rendering, alpha blending
- **Database Design** — Schema design, migrations, transactions
- **RTL Text Handling** — BiDi algorithm, Arabic reshaping
- **Software Architecture** — Modular design, separation of concerns
- **API Integration** — Twemoji CDN, Telegram Bot API
- **Business Logic** — Payment flows, credit systems, discount codes

---

## Author

**Sajjad Mazaherizaveh**

- This project was built as a commercial product for the Iranian e-commerce market
- Currently serving real users with thousands of stories generated
- Developed solo from concept to production

---

## License

This is a **proprietary commercial project**. The code in this repository is shared for portfolio/demonstration purposes only.

**Not for redistribution or commercial use.**

---

<div align="center">

*Built with passion for Persian e-commerce businesses*

</div>
