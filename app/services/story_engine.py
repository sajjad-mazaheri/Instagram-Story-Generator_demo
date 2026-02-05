"""
Instagram Story Compositor Engine for ModaMaker.

This module generates 1080x1920 Instagram story images from 1-4 product photos
and a caption text.

Key Features:
- Layout Presets: `luxury_clean` / `sale_price` / `minimal` / `editorial`
- Image Fit Modes: `cover` / `contain_blur` / `contain_solid`
- Automatic hero image selection (largest/highest quality)
- RTL text shaping for Persian/Arabic (optional dependency)
- Emoji rendering via Twemoji (cached)
- Brand logo detection from hashtags (whitelist in `assets/brands.json`)
- Logo overlay above caption/card
- Caption placement modes: `auto` / `bottom` / `center`
- Smart background trimming for studio shots

Technical Notes:
- Cards have subtle shadow for visibility on white backgrounds
- No stroke around cards (as requested)
- Supports custom box colors and opacity

Author: Sajjad Mazaherizaveh

===============================================================================
DEMO VERSION NOTICE
===============================================================================
This is a portfolio/showcase version with the following modifications:
- compose_story(): Caption rendering and logo overlay logic removed
- generate_story(): Uses lower quality JPEG encoding (60 vs 95)

The helper functions (layout, fit modes, RTL shaping, emoji, brand detection)
are fully functional to demonstrate the architecture and approach.
===============================================================================
"""

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from ..config import BRANDS_JSON, FIT_MODE_DEFAULT, GRAVITY_DEFAULT

log = logging.getLogger(__name__)
DEBUG = os.getenv("MM_DEBUG", "0") in ("1", "true", "True")


# =====================
# Background Sampling
# =====================

def _median_rgb(samples: List[Tuple[int, int, int]]) -> Tuple[int, int, int]:
    """Calculate median RGB from a list of color samples."""
    if not samples:
        return (255, 255, 255)
    rs = sorted([c[0] for c in samples])
    gs = sorted([c[1] for c in samples])
    bs = sorted([c[2] for c in samples])
    mid = len(samples) // 2
    return (int(rs[mid]), int(gs[mid]), int(bs[mid]))


def _sample_image_bg(im: Image.Image, k: int = 18) -> Tuple[int, int, int]:
    """Estimate background color from corners (robust for white studio shots)."""
    im = im.convert("RGB")
    w, h = im.size
    boxes = [(0, 0, k, k), (w - k, 0, w, k), (0, h - k, k, h), (w - k, h - k, w, h)]
    samples: List[Tuple[int, int, int]] = []
    for b in boxes:
        crop = im.crop(b).resize((6, 6), Image.BILINEAR)
        samples.extend(list(crop.getdata()))
    return _median_rgb(samples)


def _trim_uniform_bg(
    im: Image.Image,
    *,
    threshold: int = 18,
    pad: int = 8,
    min_dim_ratio: float = 0.55,
) -> Image.Image:
    """
    Trim near-uniform background around product to make it fill the cell.

    Works best for studio shots with mostly-uniform background (white/gray).

    Algorithm:
    1. Sample corners (18x18 px each) to estimate background color
    2. Create difference image against solid background
    3. Threshold and find bounding box
    4. Crop with padding, respecting minimum dimension ratio
    """
    try:
        src = im.convert("RGB")
        bg = _sample_image_bg(src)
        bg_img = Image.new("RGB", src.size, bg)
        diff = ImageChops.difference(src, bg_img).convert("L")
        diff = diff.point(lambda p: 255 if p > threshold else 0)
        bbox = diff.getbbox()
        if not bbox:
            return im

        x0, y0, x1, y1 = bbox
        x0 = max(0, x0 - pad)
        y0 = max(0, y0 - pad)
        x1 = min(src.width, x1 + pad)
        y1 = min(src.height, y1 + pad)

        # Avoid over-trimming
        if (x1 - x0) < int(src.width * float(min_dim_ratio)):
            return im
        if (y1 - y0) < int(src.height * float(min_dim_ratio)):
            return im

        return im.crop((x0, y0, x1, y1))
    except Exception:
        return im


# =====================
# Font Resolution
# =====================

def resolve_font_path(font_name: Optional[str] = None) -> str | None:
    """
    Find font file path in `assets/fonts`.

    Args:
        font_name: Base font name (without extension). E.g., 'VazirMatn' or 'Vazirmatn-Regular'.

    Returns:
        Full path to font file (.ttf/.otf/.ttc) if found, else None.
        Falls back to first available font if requested font not found.
    """
    if not font_name:
        font_name = "VazirMatn"

    try:
        project_root = Path(__file__).resolve().parents[2]
    except Exception:
        project_root = Path.cwd()

    assets_fonts_dir = (project_root / "assets" / "fonts").resolve()

    if not assets_fonts_dir.exists():
        log.warning("Font directory does not exist: %s", assets_fonts_dir)
        return None

    font_base = font_name.strip()
    if font_base.lower().endswith(('.ttf', '.otf', '.ttc')):
        font_base = os.path.splitext(font_base)[0]

    for ext in (".ttf", ".otf", ".ttc"):
        font_path = assets_fonts_dir / f"{font_base}{ext}"
        if font_path.exists():
            return str(font_path)

    # Fallback: return the first font available
    for ext in ("*.ttf", "*.otf", "*.ttc"):
        found = sorted(assets_fonts_dir.glob(ext))
        if found:
            return str(found[0])
    return None


def load_font(size: int, bold: bool = False, font_name: str | None = None) -> ImageFont.FreeTypeFont:
    """
    Load font with Persian/Arabic coverage.

    Priority:
    1) User-selected font in `assets/fonts`
    2) Bundled fallback fonts in `./fonts`
    3) System fonts
    """
    try:
        project_root = Path(__file__).resolve().parents[2]
    except Exception:
        project_root = Path.cwd()

    assets_fonts_dir = (project_root / "assets" / "fonts").resolve()
    bundle_fonts_dir = (project_root / "fonts").resolve()

    def _try_paths(paths: list[str]) -> ImageFont.FreeTypeFont | None:
        for p in paths:
            if not p:
                continue
            try:
                if os.path.exists(p):
                    return ImageFont.truetype(p, size)
            except Exception:
                continue
        return None

    # User font candidates
    user = (font_name or "").strip()
    user_base = user
    if user_base.lower().endswith(('.ttf', '.otf', '.ttc')):
        user_base = os.path.splitext(user_base)[0]

    user_candidates: list[str] = []
    if user_base:
        for ext in (".ttf", ".otf", ".ttc"):
            user_candidates.append(str(assets_fonts_dir / f"{user_base}{ext}"))
            if bold:
                user_candidates.append(str(assets_fonts_dir / f"{user_base}-Bold{ext}"))
            else:
                user_candidates.append(str(assets_fonts_dir / f"{user_base}-Regular{ext}"))

    # Default font candidates
    default_name = "VazirMatn"
    default_candidates = []
    for ext in (".ttf", ".otf", ".ttc"):
        default_candidates.append(str(assets_fonts_dir / f"{default_name}{ext}"))

    # System fallbacks
    system_candidates = [
        "C:\\Windows\\Fonts\\seguisb.ttf" if bold else "C:\\Windows\\Fonts\\segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/Library/Fonts/Arial Bold.ttf" if bold else "/Library/Fonts/Arial.ttf",
    ]

    font = _try_paths(user_candidates) or _try_paths(default_candidates) or _try_paths(system_candidates)
    if font is not None:
        return font
    return ImageFont.load_default()


# =====================
# RTL Shaping (Optional)
# =====================

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    HAS_RTL = True
except Exception:
    HAS_RTL = False


def shape_text_if_rtl(s: str) -> str:
    """
    Apply Arabic reshaping and BiDi algorithm for Persian/Arabic text.

    Required because:
    - PIL doesn't natively support RTL text
    - Arabic letters have contextual forms (initial/medial/final/isolated)
    """
    if not HAS_RTL:
        return s
    if any("\u0600" <= ch <= "\u06FF" or "\u0750" <= ch <= "\u077F" for ch in s):
        try:
            return get_display(arabic_reshaper.reshape(s))
        except Exception:
            return s
    return s


# =====================
# Emoji Helpers (Twemoji)
# =====================

_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F5FF"
    "\U0001F600-\U0001F64F"
    "\U0001F680-\U0001F6FF"
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FA6F"
    "\U0001FA70-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "]+",
    flags=re.UNICODE,
)


def strip_emojis(s: str) -> str:
    """Remove all emojis from string."""
    return _EMOJI_RE.sub("", s or "")


def split_text_emoji(s: str) -> List[Tuple[str, str]]:
    """Split text into segments of (type, content) where type is 'text' or 'emoji'."""
    out: List[Tuple[str, str]] = []
    s = s or ""
    last = 0
    for m in _EMOJI_RE.finditer(s):
        if m.start() > last:
            out.append(("text", s[last:m.start()]))
        out.append(("emoji", m.group()))
        last = m.end()
    if last < len(s):
        out.append(("text", s[last:]))
    return out or [("text", s)]


def ensure_twemoji_png(emoji: str) -> Optional[str]:
    """
    Download Twemoji PNG from CDN with local caching.

    Why:
    - PIL can't render emoji natively
    - Twemoji provides high-quality 72x72 PNGs
    - Caching prevents repeated downloads
    """
    if not emoji or not emoji.strip():
        return None

    seq = "-".join(f"{ord(ch):x}" for ch in emoji)
    cache_dir = os.path.join(tempfile.gettempdir(), "twemoji_cache")
    os.makedirs(cache_dir, exist_ok=True)
    out_path = os.path.join(cache_dir, f"{seq}.png")

    if os.path.exists(out_path):
        return out_path

    urls = [
        f"https://cdnjs.cloudflare.com/ajax/libs/twemoji/14.0.2/72x72/{seq}.png",
        f"https://twemoji.maxcdn.com/v/latest/72x72/{seq}.png",
    ]

    for url in urls:
        try:
            resp = requests.get(url, timeout=6)
            if resp.status_code == 200 and resp.content:
                with open(out_path, "wb") as fh:
                    fh.write(resp.content)
                return out_path
        except Exception:
            continue
    return None


# =====================
# Brand Logo Detection
# =====================

_BRANDS_CACHE: Optional[Dict[str, Dict]] = None


def _norm_token(s: str) -> str:
    """Normalize hashtag token for matching."""
    s = (s or "").strip()
    if s.startswith("#"):
        s = s[1:]
    s = s.lower()
    s = re.sub(r"[\s\u200c\u200d]+", "", s)
    s = s.replace("-", "").replace("_", "")
    return s


def load_brands_map() -> Dict[str, Dict]:
    """Load brand definitions from brands.json."""
    global _BRANDS_CACHE
    if _BRANDS_CACHE is not None:
        return _BRANDS_CACHE

    data: Dict[str, Dict] = {}
    try:
        path = Path(BRANDS_JSON)
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                data = raw
    except Exception:
        log.exception("Failed to read brands.json")
        data = {}

    project_root = Path(__file__).resolve().parents[2]
    for _, meta in list(data.items()):
        aliases = meta.get("aliases") or []
        meta["_aliases_norm"] = sorted({_norm_token(a) for a in aliases if a})

        fp = meta.get("file")
        if fp:
            p = Path(fp)
            if not p.is_absolute():
                p = (project_root / p).resolve()
            meta["file"] = str(p)

    _BRANDS_CACHE = data
    return data


def extract_hashtags(text: str) -> List[str]:
    """Extract hashtags from text."""
    return re.findall(r"#([0-9A-Za-z_\u0600-\u06FF]+)", text or "")


def detect_brand_logo_from_caption(caption: str) -> Tuple[Optional[str], str, Optional[str]]:
    """
    Check caption for brand hashtags and return logo path.

    Policy:
    - Only detects from hashtags
    - Exact match with whitelist names
    - If multiple brands found, no logo is used

    Returns:
        (logo_path or None, cleaned_caption, brand_name or None)
    """
    caption = caption or ""
    brands = load_brands_map()
    if not brands:
        return None, caption, None

    tags = extract_hashtags(caption)
    tokens = {_norm_token(t) for t in tags}
    if not tokens:
        return None, caption, None

    matched: List[Tuple[str, Dict]] = []
    for brand_key, meta in brands.items():
        aliases_norm = set(meta.get("_aliases_norm") or [])
        if tokens & aliases_norm:
            matched.append((brand_key, meta))

    if len(matched) != 1:
        return None, caption, None

    brand_key, meta = matched[0]
    logo_path = meta.get("file")
    if not logo_path or not Path(logo_path).exists():
        return None, caption, None

    brand_name = meta.get("display_name") or brand_key.replace("_", " ").title()
    return logo_path, caption, brand_name


# =====================
# Canvas Parameters
# =====================

CANVAS_W, CANVAS_H = 1080, 1920
OUTER = 28  # Outer margin
GAP = 18    # Gap between cells
RADIUS = 32 # Corner radius


# =====================
# Preset Definitions
# =====================

PRESETS: Dict[str, Dict] = {
    "luxury_clean": {
        "label": "Luxury",
        "layout": "luxury",
        "fit_mode": "contain_blur",
        "gravity": "center",
        "img_scale": 0.96,
        "caption_mode": "auto",
        "text_style": "white_card",
    },
    "sale_price": {
        "label": "Sale",
        "layout": "sale",
        "fit_mode": "cover",
        "gravity": "center",
        "img_scale": 0.98,
        "caption_mode": "auto",
        "text_style": "black_card",
    },
    "minimal": {
        "label": "Minimal",
        "layout": "minimal",
        "fit_mode": "contain_solid",
        "gravity": "center",
        "img_scale": 0.97,
        "caption_mode": "auto",
        "text_style": "plain",
    },
    "editorial": {
        "label": "Editorial",
        "layout": "editorial",
        "fit_mode": "contain_blur",
        "gravity": "center",
        "img_scale": 0.94,
        "caption_mode": "bottom",
        "text_style": "white_card",
    },
}


# =====================
# Fit / Gravity Helpers
# =====================

def normalize_fit_mode(mode: Optional[str]) -> str:
    """Normalize fit mode string to canonical form."""
    m = (mode or FIT_MODE_DEFAULT or "contain_blur").strip().lower()
    m = m.replace("-", "_")
    aliases = {
        "blur": "contain_blur",
        "containblur": "contain_blur",
        "contain_blur": "contain_blur",
        "solid": "contain_solid",
        "containsolid": "contain_solid",
        "contain_solid": "contain_solid",
        "cover": "cover",
    }
    return aliases.get(m, m)


def normalize_gravity(g: Optional[str]) -> str:
    """Normalize gravity setting."""
    g = (g or GRAVITY_DEFAULT or "center").strip().lower()
    return g


def fit_cover(im: Image.Image, W: int, H: int) -> Image.Image:
    """Scale and crop image to exactly fill target dimensions."""
    w, h = im.size
    s = max(W / w, H / h)
    im = im.resize((int(w * s), int(h * s)), Image.LANCZOS)
    L, T = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((L, T, L + W, T + H))


def fit_contain(im: Image.Image, W: int, H: int) -> Image.Image:
    """Scale image to fit within target dimensions, maintaining aspect ratio."""
    w, h = im.size
    s = min(W / w, H / h)
    return im.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)


def gravity_offset(iw: int, ih: int, bw: int, bh: int, g: str) -> Tuple[int, int]:
    """Calculate offset for positioning image within box based on gravity."""
    dx = (bw - iw) // 2
    dy = (bh - ih) // 2
    g = (g or "center").lower()
    if g == "top":
        dy = 0
    if g == "bottom":
        dy = bh - ih
    if g == "left":
        dx = 0
    if g == "right":
        dx = bw - iw
    return dx, dy


def rounded_paste(canvas: Image.Image, im: Image.Image, x: int, y: int, w: int, h: int, rad: int = RADIUS):
    """Paste image with rounded corners."""
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w, h), radius=rad, fill=255)
    canvas.paste(im, (x, y), mask)


def paste_cell_with_mode(
    canvas: Image.Image,
    im: Image.Image,
    x: int,
    y: int,
    w: int,
    h: int,
    rad: int,
    mode: str,
    gravity: str,
    bg_color: Tuple[int, int, int],
    scale: float,
):
    """
    Place image in a rounded cell with specified fit mode.

    When `scale` is less than 1.0, creates breathing room around the image.
    """
    mode = normalize_fit_mode(mode)
    gravity = normalize_gravity(gravity)
    scale = max(0.84, min(1.0, float(scale or 1.0)))

    if mode == "cover":
        return rounded_paste(canvas, fit_cover(im, w, h), x, y, w, h, rad)

    # For contain modes, optionally trim uniform backgrounds
    if os.getenv("MM_TRIM_BG", "1") in ("1", "true", "True"):
        im = _trim_uniform_bg(im)

    # Background for contain modes
    if mode == "contain_blur":
        bg = fit_cover(im, w, h).filter(ImageFilter.GaussianBlur(28))
    else:
        bg = Image.new("RGB", (w, h), bg_color)

    cell = bg.copy()
    target_w, target_h = max(1, int(w * scale)), max(1, int(h * scale))
    imc = fit_contain(im, target_w, target_h)
    dx, dy = gravity_offset(imc.width, imc.height, w, h, gravity)
    cell.paste(imc, (dx, dy))
    rounded_paste(canvas, cell, x, y, w, h, rad)


# =====================
# Layout Functions
# =====================

def _boxes_luxury(n: int, *, content_h: int) -> List[Tuple[int, int, int, int]]:
    """Luxury layout: symmetric and classic, all images similar size."""
    n = max(1, min(int(n), 4))
    W, H = CANVAS_W - OUTER * 2, int(content_h)
    x0, y0 = OUTER, OUTER

    if n == 1:
        return [(x0, y0, W, H)]
    if n == 2:
        h = (H - GAP) // 2
        return [(x0, y0, W, h), (x0, y0 + h + GAP, W, h)]
    if n == 3:
        h_top = int((H - GAP) * 0.58)
        h_bot = (H - GAP) - h_top
        w_bot = (W - GAP) // 2
        y2 = y0 + h_top + GAP
        return [(x0, y0, W, h_top), (x0, y2, w_bot, h_bot), (x0 + w_bot + GAP, y2, w_bot, h_bot)]

    w = (W - GAP) // 2
    h = (H - GAP) // 2
    return [
        (x0, y0, w, h),
        (x0 + w + GAP, y0, w, h),
        (x0, y0 + h + GAP, w, h),
        (x0 + w + GAP, y0 + h + GAP, w, h),
    ]


def _boxes_sale(n: int, *, content_h: int) -> List[Tuple[int, int, int, int]]:
    """Sale layout: one large hero with smaller images on the side/bottom."""
    n = max(1, min(int(n), 4))
    W, H = CANVAS_W - OUTER * 2, int(content_h)
    x0, y0 = OUTER, OUTER

    if n == 1:
        return [(x0, y0, W, H)]
    if n == 2:
        w = (W - GAP) // 2
        return [(x0, y0, w, H), (x0 + w + GAP, y0, w, H)]
    if n == 3:
        w_hero = int((W - GAP) * 0.65)
        w_side = (W - GAP) - w_hero
        h_side = (H - GAP) // 2
        x_side = x0 + w_hero + GAP
        return [
            (x0, y0, w_hero, H),
            (x_side, y0, w_side, h_side),
            (x_side, y0 + h_side + GAP, w_side, h_side),
        ]

    h_top = int((H - GAP) * 0.65)
    h_bot = (H - GAP) - h_top
    w = (W - 2 * GAP) // 3
    y2 = y0 + h_top + GAP
    return [
        (x0, y0, W, h_top),
        (x0, y2, w, h_bot),
        (x0 + w + GAP, y2, w, h_bot),
        (x0 + 2 * (w + GAP), y2, w, h_bot),
    ]


def _boxes_minimal(n: int, *, content_h: int) -> List[Tuple[int, int, int, int]]:
    """Minimal layout: more whitespace, smaller centered images."""
    n = max(1, min(int(n), 4))
    outer = OUTER + 60
    gap = GAP + 20
    W, H = CANVAS_W - outer * 2, int(content_h) - 120
    x0, y0 = outer, outer + 60

    if n == 1:
        return [(x0, y0, W, H)]
    if n == 2:
        h = (H - gap) // 2
        return [(x0, y0, W, h), (x0, y0 + h + gap, W, h)]
    if n == 3:
        h_top = int((H - gap) * 0.55)
        h_bot = (H - gap) - h_top
        w = (W - gap) // 2
        y2 = y0 + h_top + gap
        return [(x0, y0, W, h_top), (x0, y2, w, h_bot), (x0 + w + gap, y2, w, h_bot)]

    w = (W - gap) // 2
    h = (H - gap) // 2
    return [
        (x0, y0, w, h),
        (x0 + w + gap, y0, w, h),
        (x0, y0 + h + gap, w, h),
        (x0 + w + gap, y0 + h + gap, w, h),
    ]


def _boxes_editorial(n: int, *, content_h: int) -> List[Tuple[int, int, int, int]]:
    """Editorial layout: hero big, strip of thumbnails."""
    n = max(1, min(int(n), 4))
    W, H = CANVAS_W - OUTER * 2, int(content_h)
    x0, y0 = OUTER, OUTER

    if n == 1:
        return [(x0, y0, W, H)]

    h_hero = int((H - GAP) * 0.72)
    h_th = (H - GAP) - h_hero
    y2 = y0 + h_hero + GAP

    if n == 2:
        return [(x0, y0, W, h_hero), (x0, y2, W, h_th)]
    if n == 3:
        w = (W - GAP) // 2
        return [(x0, y0, W, h_hero), (x0, y2, w, h_th), (x0 + w + GAP, y2, w, h_th)]

    w = (W - 2 * GAP) // 3
    return [
        (x0, y0, W, h_hero),
        (x0, y2, w, h_th),
        (x0 + w + GAP, y2, w, h_th),
        (x0 + 2 * (w + GAP), y2, w, h_th),
    ]


def grid_boxes(
    preset_key: str,
    n: int,
    *,
    reserved_bottom: int = 0,
    reserved_top: int = 0,
) -> List[Tuple[int, int, int, int]]:
    """
    Calculate grid cell positions for a given preset and image count.

    Args:
        preset_key: One of the defined preset keys
        n: Number of images (1-4)
        reserved_bottom: Space reserved at bottom for caption
        reserved_top: Space reserved at top

    Returns:
        List of (x, y, width, height) tuples for each cell
    """
    preset = PRESETS.get(preset_key) or PRESETS["luxury_clean"]
    layout = preset.get("layout", "luxury")
    content_h = (CANVAS_H - OUTER * 2) - int(reserved_bottom or 0) - int(reserved_top or 0)
    content_h = max(500, int(content_h))

    if layout == "sale":
        boxes = _boxes_sale(n, content_h=content_h)
    elif layout == "minimal":
        boxes = _boxes_minimal(n, content_h=content_h)
    elif layout == "editorial":
        boxes = _boxes_editorial(n, content_h=content_h)
    else:
        boxes = _boxes_luxury(n, content_h=content_h)

    if reserved_top:
        rt = int(reserved_top)
        boxes = [(x, y + rt, w, h) for (x, y, w, h) in boxes]
    return boxes


# =====================
# Caption Rendering
# =====================

def draw_caption_card(
    draw: ImageDraw.ImageDraw,
    canvas: Image.Image,
    text: str,
    box: Tuple[int, int, int, int],
    font: ImageFont.FreeTypeFont,
    text_color: Tuple[int, int, int],
    bg_color: Tuple[int, int, int, int],
    radius: int = 12,
):
    """
    Draw a caption card with background.

    Args:
        draw: ImageDraw instance
        canvas: Canvas image (for alpha compositing)
        text: Caption text
        box: (x0, y0, x1, y1) bounding box
        font: Font to use
        text_color: RGB text color
        bg_color: RGBA background color
        radius: Corner radius
    """
    x0, y0, x1, y1 = box

    # Create card layer with transparency
    card_layer = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
    card_draw = ImageDraw.Draw(card_layer)
    card_draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=bg_color)

    # Composite card onto canvas
    canvas.paste(Image.alpha_composite(
        canvas.convert('RGBA'),
        card_layer
    ).convert('RGB'), (0, 0))

    # Render text with RTL support
    shaped_text = shape_text_if_rtl(text)

    # Calculate text position (centered)
    bbox = font.getbbox(shaped_text)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    text_x = x0 + (x1 - x0 - text_w) // 2
    text_y = y0 + (y1 - y0 - text_h) // 2

    draw.text((text_x, text_y), shaped_text, fill=text_color, font=font)


# =====================
# Main Composition
# =====================

def compose_story(
    images: List[Image.Image],
    caption: str,
    *,
    preset: str = "luxury_clean",
    fit_mode: Optional[str] = None,
    font_name: Optional[str] = None,
    font_size: int = 36,
    text_align: str = "center",
    box_color: Optional[Tuple[int, int, int]] = None,
    box_opacity: int = 100,
) -> Image.Image:
    """
    Compose an Instagram story from product images and caption.

    Args:
        images: List of 1-4 product images
        caption: Caption text
        preset: Layout preset key
        fit_mode: Image fit mode override
        font_name: Font name for caption
        font_size: Font size for caption
        text_align: Text alignment ('left', 'center', 'right')
        box_color: Optional RGB color for caption box
        box_opacity: Opacity of caption box (0-100)

    Returns:
        Composed story image (1080x1920)
    """
    preset_config = PRESETS.get(preset, PRESETS["luxury_clean"])
    fit_mode = fit_mode or preset_config.get("fit_mode", "contain_blur")
    img_scale = preset_config.get("img_scale", 0.96)
    text_style = preset_config.get("text_style", "white_card")

    # Create canvas
    canvas = Image.new("RGB", (CANVAS_W, CANVAS_H), (255, 255, 255))

    # Detect brand logo
    logo_path, cleaned_caption, brand_name = detect_brand_logo_from_caption(caption)

    # Calculate caption height
    caption_h = 200 if cleaned_caption else 0

    # Get grid boxes
    boxes = grid_boxes(preset, len(images), reserved_bottom=caption_h)

    # Place images
    bg_color = (245, 245, 245)
    for i, (x, y, w, h) in enumerate(boxes):
        if i < len(images):
            paste_cell_with_mode(
                canvas, images[i],
                x, y, w, h,
                RADIUS, fit_mode, "center", bg_color, img_scale
            )

    # DEMO: Caption rendering logic removed
    # Production version includes:
    # - Text style detection (white_card, black_card, glass, plain)
    # - Custom box color with opacity
    # - Auto text color based on background luminance
    # - RTL-aware text positioning

    # DEMO: Logo overlay logic removed
    # Production version includes:
    # - Brand logo scaling and positioning
    # - Alpha compositing for transparency

    return canvas


# =====================
# Public API
# =====================

def generate_story(
    image_paths: List[str],
    caption: str,
    **kwargs
) -> bytes:
    """
    Generate story image and return as JPEG bytes.

    Args:
        image_paths: List of paths to product images
        caption: Caption text
        **kwargs: Additional options passed to compose_story

    Returns:
        JPEG image bytes
    """
    images = []
    for path in image_paths[:4]:  # Max 4 images
        try:
            img = Image.open(path).convert("RGB")
            images.append(img)
        except Exception as e:
            log.error(f"Failed to load image {path}: {e}")

    if not images:
        raise ValueError("No valid images provided")

    story = compose_story(images, caption, **kwargs)

    # DEMO: JPEG encoding with quality optimization removed
    # Production version uses quality=95 with optimized encoding
    import io
    buffer = io.BytesIO()
    story.save(buffer, format="JPEG", quality=60)  # DEMO: Lower quality
    buffer.seek(0)
    return buffer.getvalue()
