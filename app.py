import io
import random
import string
import re
import json
import time
import os
import urllib.parse
import urllib.request
from pathlib import Path

import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas


# =========================================================
# การตั้งค่าหลัก
# =========================================================

PAGE_WIDTH = 1240
PAGE_HEIGHT = 1754

WHITE = (255, 255, 255)
BLACK = (20, 20, 20)
GRAY = (145, 145, 145)
LIGHT_GRAY = (210, 210, 210)

# =========================================================
# ระบบค้นภาพจาก Unsplash / Pexels / Pixabay
# =========================================================
WEB_ASSET_DIR = Path("assets/web_images")
WEB_ASSET_DIR.mkdir(parents=True, exist_ok=True)
WEB_USER_AGENT = "WorksheetGeneratorV2/2.1 (educational worksheet generator)"
UNSPLASH_API_BASE = "https://api.unsplash.com"
DEFAULT_UNSPLASH_KEY = os.getenv("UNSPLASH_ACCESS_KEY", "").strip()
SUPPORTED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}

CATEGORY_TERMS = {
    "Animals": [
        "ant", "bear", "cat", "dog", "elephant", "fish", "frog", "giraffe",
        "lion", "monkey", "mouse", "panda", "penguin", "rabbit", "tiger",
        "turtle", "zebra", "cow", "chicken", "duck",
    ],
    "Fruits": [
        "apple", "banana", "orange", "strawberry", "watermelon", "grape",
        "pear", "pineapple", "peach", "lemon", "lime", "mango", "kiwi",
        "cherry", "blueberry", "raspberry", "coconut", "avocado", "papaya", "melon",
    ],
    "Vehicles": [
        "car", "bus", "truck", "train", "airplane", "helicopter", "boat",
        "bicycle", "motorcycle", "fire truck", "ambulance", "tractor",
        "school bus", "taxi", "police car", "rocket", "submarine", "scooter",
        "van", "dump truck",
    ],
    "Objects": [
        "ball", "book", "pencil", "backpack", "chair", "table", "clock",
        "umbrella", "hat", "shoe", "cup", "spoon", "plate", "scissors",
        "crayon", "ruler", "toy", "kite", "camera", "key",
    ],
}


def _safe_filename(text):
    text = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(text)).strip("_")
    return text[:100] or "image"


def _metadata_path(provider, term):
    return WEB_ASSET_DIR / f"{_safe_filename(provider)}__{_safe_filename(term)}.json"


def _image_path(provider, term):
    return WEB_ASSET_DIR / f"{_safe_filename(provider)}__{_safe_filename(term)}.png"


def _http_json(url, headers=None):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": WEB_USER_AGENT, **(headers or {})},
    )
    with urllib.request.urlopen(request, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))


def _download_bytes(url, headers=None):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": WEB_USER_AGENT, **(headers or {})},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def _make_line_art(image, threshold=210):
    """แปลงภาพเว็บเป็นภาพลายเส้นขาวดำสำหรับใบงาน."""
    image = image.convert("RGB")
    gray = image.convert("L")
    gray = ImageOps.autocontrast(gray) if "ImageOps" in globals() else gray
    edges = gray.filter(ImageFilter.FIND_EDGES)
    edges = ImageOps.autocontrast(edges) if "ImageOps" in globals() else edges
    # ขยายเส้นเล็กน้อยและกลับด้านให้เส้นเป็นสีดำบนพื้นขาว
    edges = edges.point(lambda p: 0 if p < threshold else 255)
    rgba = Image.new("RGBA", edges.size, (255, 255, 255, 0))
    rgba.paste((20, 20, 20, 255), mask=edges.point(lambda p: 255 - p))
    return rgba


def _search_unsplash(term, api_key):
    if not api_key:
        return None
    query = urllib.parse.urlencode({"query": term, "per_page": 10, "orientation": "squarish"})
    data = _http_json(
        f"{UNSPLASH_API_BASE}/search/photos?{query}",
        {"Authorization": f"Client-ID {api_key}"},
    )
    results = data.get("results", [])
    if not results:
        return None
    item = results[0]
    return {
        "provider": "Unsplash",
        "title": item.get("alt_description") or item.get("description") or term,
        "creator": (item.get("user") or {}).get("name", "Unknown"),
        "creator_url": (item.get("user") or {}).get("links", {}).get("html", ""),
        "source_page": item.get("links", {}).get("html", ""),
        "image_url": (item.get("urls") or {}).get("small") or (item.get("urls") or {}).get("regular"),
        "download_location": (item.get("links") or {}).get("download_location"),
        "id": item.get("id", ""),
    }


def _search_pexels(term, api_key):
    if not api_key:
        return None
    query = urllib.parse.urlencode({"query": term, "per_page": 10, "orientation": "square"})
    data = _http_json(
        f"https://api.pexels.com/v1/search?{query}",
        {"Authorization": api_key},
    )
    photos = data.get("photos", [])
    if not photos:
        return None
    item = photos[0]
    src = item.get("src") or {}
    return {
        "provider": "Pexels",
        "title": term,
        "creator": (item.get("photographer") or "Unknown"),
        "creator_url": item.get("photographer_url", ""),
        "source_page": item.get("url", ""),
        "image_url": src.get("large") or src.get("medium") or src.get("original"),
        "download_location": None,
        "id": str(item.get("id", "")),
    }


def _search_pixabay(term, api_key):
    if not api_key:
        return None
    query = urllib.parse.urlencode({
        "key": api_key, "q": term, "image_type": "photo",
        "orientation": "horizontal", "per_page": 10, "safesearch": "true",
    })
    data = _http_json(f"https://pixabay.com/api/?{query}")
    hits = data.get("hits", [])
    if not hits:
        return None
    item = hits[0]
    return {
        "provider": "Pixabay",
        "title": term,
        "creator": item.get("user", "Unknown"),
        "creator_url": f"https://pixabay.com/users/{item.get('user', '')}-{item.get('user_id', '')}/" if item.get("user") else "",
        "source_page": item.get("pageURL", ""),
        "image_url": item.get("webformatURL") or item.get("largeImageURL"),
        "download_location": None,
        "id": str(item.get("id", "")),
    }


def _get_web_image(term, output_size=260):
    """ค้นและแคชภาพ โดยใช้ Unsplash เป็นแหล่งหลัก แล้ว fallback ไป Pexels/Pixabay."""
    providers = [
        ("Unsplash", st.session_state.get("unsplash_key", ""), _search_unsplash),
        ("Pexels", st.session_state.get("pexels_key", ""), _search_pexels),
        ("Pixabay", st.session_state.get("pixabay_key", ""), _search_pixabay),
    ]

    for provider, api_key, search_func in providers:
        if not api_key:
            continue

        image_path = _image_path(provider, term)
        metadata_path = _metadata_path(provider, term)
        if image_path.exists() and metadata_path.exists():
            try:
                with Image.open(image_path) as cached:
                    icon = cached.convert("RGBA")
                    icon.thumbnail((output_size, output_size), Image.Resampling.LANCZOS)
                    return icon.copy()
            except Exception:
                pass

        try:
            result = search_func(term, api_key)
            if not result or not result.get("image_url"):
                continue

            # Unsplash กำหนดให้เรียก download_location เมื่อมีการดาวน์โหลด
            if provider == "Unsplash" and result.get("download_location"):
                try:
                    _http_json(
                        result["download_location"],
                        {"Authorization": f"Client-ID {api_key}"},
                    )
                except Exception:
                    pass

            raw = _download_bytes(result["image_url"])
            with Image.open(io.BytesIO(raw)) as source:
                image = source.convert("RGBA")
                image.thumbnail((900, 900), Image.Resampling.LANCZOS)
                if st.session_state.get("web_line_art", True):
                    image = _make_line_art(image)
                image.save(image_path, format="PNG", optimize=True)

            result.update({
                "term": term,
                "downloaded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "license_note": "Use subject to the provider's current license/API terms; verify before commercial distribution.",
                "cached_file": str(image_path),
            })
            metadata_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

            with Image.open(image_path) as cached:
                icon = cached.convert("RGBA")
                icon.thumbnail((output_size, output_size), Image.Resampling.LANCZOS)
                return icon.copy()
        except Exception:
            continue

    return None


# =========================================================
# ระบบฟอนต์
# =========================================================

def find_font(bold=False):
    """เลือกฟอนต์ Comic Neue สำหรับใบงานเด็ก และมีฟอนต์สำรองสำหรับ Cloud."""
    preferred_names = (
        ["ComicNeue-Bold.otf", "ComicNeue-Bold.ttf", "Lato-Bold.ttf", "DejaVuSans-Bold.ttf"]
        if bold else
        ["ComicNeue-Regular.otf", "ComicNeue-Regular.ttf", "Lato-Regular.ttf", "DejaVuSans.ttf"]
    )
    roots = [
        Path("assets/fonts"),
        Path("/usr/share/fonts/opentype/comic-neue"),
        Path("/usr/share/fonts/truetype/lato"),
        Path("/usr/share/fonts/truetype/dejavu"),
        Path("/usr/share/fonts"),
        Path("/usr/local/share/fonts"),
    ]
    for name in preferred_names:
        for root in roots:
            candidate = root / name
            if candidate.is_file():
                return str(candidate)
    # รองรับเครื่อง Windows กรณีรันในเครื่อง
    windows_candidates = (
        [r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\tahomabd.ttf"]
        if bold else
        [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\tahoma.ttf"]
    )
    for candidate in windows_candidates:
        if Path(candidate).is_file():
            return candidate
    raise FileNotFoundError(
        "ไม่พบฟอนต์ กรุณาตรวจสอบโฟลเดอร์ assets/fonts หรือ packages.txt"
    )


REGULAR_FONT = find_font(False)
BOLD_FONT = find_font(True)


def get_font(size, bold=False):
    path = BOLD_FONT if bold else REGULAR_FONT
    return ImageFont.truetype(path, size=size)


# =========================================================
# เครื่องมือจัดหน้า
# =========================================================

def draw_centered_text(draw, box, text, text_font, fill=BLACK):
    x1, y1, x2, y2 = box
    text = str(text)
    # ลดขนาดอัตโนมัติเมื่อข้อความยาว ป้องกันล้นกรอบ/ชนภาพ
    size = getattr(text_font, "size", 30)
    min_size = max(14, int(size * 0.68))
    font = text_font
    while size > min_size:
        bounds = draw.textbbox((0, 0), text, font=font)
        if (bounds[2] - bounds[0] <= x2 - x1 - 12 and
                bounds[3] - bounds[1] <= y2 - y1 - 8):
            break
        size -= 1
        font = ImageFont.truetype(font.path, size=size)
    bounds = draw.textbbox((0, 0), text, font=font)
    text_width = bounds[2] - bounds[0]
    text_height = bounds[3] - bounds[1]
    x = x1 + ((x2 - x1) - text_width) / 2
    y = y1 + ((y2 - y1) - text_height) / 2 - bounds[1]
    draw.text((x, y), text, font=font, fill=fill)


def rounded_panel(draw, box, radius=24, width=4):
    draw.rounded_rectangle(
        box,
        radius=radius,
        fill=WHITE,
        outline=BLACK,
        width=width,
    )


def activity_badge(draw, x, y, number):
    draw.ellipse(
        (x, y, x + 48, y + 48),
        fill=BLACK,
    )

    draw_centered_text(
        draw,
        (x, y, x + 48, y + 48),
        str(number),
        get_font(29, True),
        WHITE,
    )


def draw_dashed_line(
    draw,
    start,
    end,
    dash_length=10,
    gap=8,
    fill=GRAY,
    width=2,
):
    x1, y1 = start
    x2, y2 = end

    if abs(x2 - x1) >= abs(y2 - y1):
        current = x1

        while current < x2:
            draw.line(
                (
                    current,
                    y1,
                    min(current + dash_length, x2),
                    y2,
                ),
                fill=fill,
                width=width,
            )
            current += dash_length + gap

    else:
        current = y1

        while current < y2:
            draw.line(
                (
                    x1,
                    current,
                    x2,
                    min(current + dash_length, y2),
                ),
                fill=fill,
                width=width,
            )
            current += dash_length + gap


def draw_tracing_text(
    image,
    position,
    text,
    size,
    spacing=6,
):
    x, y = position
    tracing_font = get_font(size, True)

    mask = Image.new("L", image.size, 0)
    mask_draw = ImageDraw.Draw(mask)

    mask_draw.text(
        (x, y),
        str(text),
        font=tracing_font,
        fill=255,
        stroke_width=1,
        stroke_fill=255,
    )

    outline = mask.filter(ImageFilter.FIND_EDGES)
    output_draw = ImageDraw.Draw(image)

    bounds = mask_draw.textbbox(
        (x, y),
        str(text),
        font=tracing_font,
    )

    left = max(0, bounds[0] - 5)
    top = max(0, bounds[1] - 5)
    right = min(image.width, bounds[2] + 5)
    bottom = min(image.height, bounds[3] + 5)

    outline_pixels = outline.load()

    for py in range(top, bottom, spacing):
        for px in range(left, right, spacing):
            found = False

            for check_y in range(
                py,
                min(py + spacing, bottom),
            ):
                for check_x in range(
                    px,
                    min(px + spacing, right),
                ):
                    if outline_pixels[check_x, check_y] > 25:
                        found = True
                        break

                if found:
                    break

            if found:
                radius = 2

                output_draw.ellipse(
                    (
                        px - radius,
                        py - radius,
                        px + radius,
                        py + radius,
                    ),
                    fill=BLACK,
                )


def paste_icon(page, icon, box, padding=10):
    """วางภาพให้อยู่ในกรอบอย่างพอดี ไม่ยืด ไม่ครอป และไม่ชนขอบ."""
    x1, y1, x2, y2 = [int(v) for v in box]
    available_width = max(1, x2 - x1 - padding * 2)
    available_height = max(1, y2 - y1 - padding * 2)
    fitted = icon.convert("RGBA").copy()
    fitted.thumbnail((available_width, available_height), Image.Resampling.LANCZOS)
    x = x1 + (x2 - x1 - fitted.width) // 2
    y = y1 + (y2 - y1 - fitted.height) // 2
    page.paste(fitted, (x, y), fitted)


# =========================================================
# เครื่องมือวาดภาพความละเอียดสูง
# =========================================================

ICON_SIZE = 600
ICON_LINE = 12


def new_icon_canvas():
    return Image.new(
        "RGBA",
        (ICON_SIZE, ICON_SIZE),
        (255, 255, 255, 0),
    )


def eye(draw, x, y, radius=10):
    draw.ellipse(
        (
            x - radius,
            y - radius,
            x + radius,
            y + radius,
        ),
        fill=BLACK,
    )


def smile(draw, box):
    draw.arc(
        box,
        start=10,
        end=170,
        fill=BLACK,
        width=8,
    )


def draw_cat_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.arc(
        (390, 295, 565, 535),
        start=255,
        end=95,
        fill=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (185, 300, 425, 540),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.polygon(
        [(170, 160), (155, 35), (260, 115)],
        fill=WHITE,
        outline=BLACK,
    )
    draw.line(
        [(170, 160), (155, 35), (260, 115)],
        fill=BLACK,
        width=ICON_LINE,
        joint="curve",
    )
    draw.polygon(
        [(340, 110), (460, 40), (430, 175)],
        fill=WHITE,
        outline=BLACK,
    )
    draw.line(
        [(340, 110), (460, 40), (430, 175)],
        fill=BLACK,
        width=ICON_LINE,
        joint="curve",
    )
    draw.ellipse(
        (125, 90, 475, 390),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    eye(draw, 235, 225, 13)
    eye(draw, 365, 225, 13)
    draw.polygon(
        [(300, 260), (282, 280), (318, 280)],
        fill=BLACK,
    )
    draw.arc(
        (260, 265, 302, 320),
        0,
        100,
        fill=BLACK,
        width=7,
    )
    draw.arc(
        (298, 265, 340, 320),
        80,
        180,
        fill=BLACK,
        width=7,
    )
    for offset in [-28, 0, 28]:
        draw.line(
            (195, 280 + offset, 95, 260 + offset),
            fill=BLACK,
            width=6,
        )
        draw.line(
            (405, 280 + offset, 505, 260 + offset),
            fill=BLACK,
            width=6,
        )
    draw.arc(
        (190, 455, 300, 560),
        180,
        360,
        fill=BLACK,
        width=ICON_LINE,
    )
    draw.arc(
        (310, 455, 420, 560),
        180,
        360,
        fill=BLACK,
        width=ICON_LINE,
    )
    return image


def draw_dog_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.ellipse(
        (80, 100, 225, 335),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (375, 100, 520, 335),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (185, 305, 415, 540),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (125, 85, 475, 390),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (300, 155, 405, 270),
        fill=WHITE,
        outline=BLACK,
        width=8,
    )
    eye(draw, 220, 225, 13)
    eye(draw, 350, 225, 13)
    draw.ellipse(
        (270, 270, 330, 315),
        fill=BLACK,
    )
    smile(draw, (245, 295, 300, 350))
    smile(draw, (300, 295, 355, 350))
    draw.line(
        (190, 365, 410, 365),
        fill=BLACK,
        width=14,
    )
    draw.ellipse(
        (275, 355, 325, 405),
        fill=WHITE,
        outline=BLACK,
        width=7,
    )
    draw.arc(
        (195, 455, 295, 555),
        180,
        360,
        fill=BLACK,
        width=ICON_LINE,
    )
    draw.arc(
        (305, 455, 405, 555),
        180,
        360,
        fill=BLACK,
        width=ICON_LINE,
    )
    return image


def draw_rabbit_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.ellipse(
        (170, 20, 275, 260),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (325, 20, 430, 260),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (185, 330, 415, 555),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (130, 180, 470, 455),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    eye(draw, 235, 305, 12)
    eye(draw, 365, 305, 12)
    draw.polygon(
        [(300, 335), (280, 355), (320, 355)],
        fill=BLACK,
    )
    smile(draw, (255, 345, 303, 390))
    smile(draw, (298, 345, 346, 390))
    return image


def draw_fish_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.polygon(
        [(430, 300), (560, 190), (540, 300), (560, 410)],
        fill=WHITE,
        outline=BLACK,
    )
    draw.line(
        [(430, 300), (560, 190), (540, 300), (560, 410)],
        fill=BLACK,
        width=ICON_LINE,
        joint="curve",
    )
    draw.ellipse(
        (65, 145, 470, 455),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.polygon(
        [(280, 325), (360, 430), (220, 395)],
        fill=WHITE,
        outline=BLACK,
    )
    draw.line(
        [(280, 325), (360, 430), (220, 395)],
        fill=BLACK,
        width=9,
        joint="curve",
    )
    eye(draw, 165, 255, 14)
    return image


def draw_apple_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.line(
        (305, 145, 320, 55),
        fill=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (305, 55, 470, 145),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (95, 140, 340, 520),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (260, 140, 505, 520),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (150, 145, 450, 505),
        fill=WHITE,
    )
    draw.arc(
        (95, 140, 340, 520),
        80,
        280,
        fill=BLACK,
        width=ICON_LINE,
    )
    draw.arc(
        (260, 140, 505, 520),
        260,
        100,
        fill=BLACK,
        width=ICON_LINE,
    )
    eye(draw, 235, 320, 12)
    eye(draw, 365, 320, 12)
    smile(draw, (255, 320, 345, 400))
    return image


def draw_orange_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.ellipse(
        (105, 130, 495, 530),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.line(
        (300, 140, 320, 65),
        fill=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (315, 50, 475, 135),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    eye(draw, 235, 320, 12)
    eye(draw, 365, 320, 12)
    smile(draw, (255, 320, 345, 400))
    return image


def draw_strawberry_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.polygon(
        [
            (145, 155),
            (455, 155),
            (410, 350),
            (300, 545),
            (190, 350),
        ],
        fill=WHITE,
    )
    draw.line(
        [
            (145, 155),
            (455, 155),
            (410, 350),
            (300, 545),
            (190, 350),
            (145, 155),
        ],
        fill=BLACK,
        width=ICON_LINE,
        joint="curve",
    )
    return image


def draw_pear_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.line(
        (305, 140, 325, 55),
        fill=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (320, 55, 470, 135),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (205, 115, 395, 340),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (110, 265, 490, 535),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (180, 220, 420, 410),
        fill=WHITE,
    )
    eye(draw, 240, 350, 11)
    eye(draw, 360, 350, 11)
    smile(draw, (260, 350, 340, 420))
    return image


def draw_pencil_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    body = [
        (100, 420),
        (370, 150),
        (465, 245),
        (195, 515),
    ]
    draw.polygon(
        body,
        fill=WHITE,
        outline=BLACK,
    )
    draw.line(
        body + [body[0]],
        fill=BLACK,
        width=ICON_LINE,
        joint="curve",
    )
    return image


def draw_book_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.polygon(
        [
            (70, 130),
            (290, 175),
            (290, 510),
            (70, 465),
        ],
        fill=WHITE,
    )
    draw.line(
        [
            (70, 130),
            (290, 175),
            (290, 510),
            (70, 465),
            (70, 130),
        ],
        fill=BLACK,
        width=ICON_LINE,
        joint="curve",
    )
    draw.polygon(
        [
            (290, 175),
            (530, 130),
            (530, 465),
            (290, 510),
        ],
        fill=WHITE,
    )
    draw.line(
        [
            (290, 175),
            (530, 130),
            (530, 465),
            (290, 510),
            (290, 175),
        ],
        fill=BLACK,
        width=ICON_LINE,
        joint="curve",
    )
    return image


def draw_backpack_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.rounded_rectangle(
        (120, 120, 480, 540),
        radius=100,
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    return image


def draw_ball_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    circle = (85, 85, 515, 515)
    draw.ellipse(
        circle,
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.arc(
        circle,
        35,
        145,
        fill=BLACK,
        width=10,
    )
    draw.arc(
        circle,
        215,
        325,
        fill=BLACK,
        width=10,
    )
    return image



def _clean_item_name(path):
    """ใช้ชื่อไฟล์เป็นชื่อภาพ/คำศัพท์ โดยตัดนามสกุลออกและแทน _ - ด้วยช่องว่าง."""
    return re.sub(r"\s+", " ", path.stem.replace("_", " ").replace("-", " ")).strip()


def _uploaded_asset_store():
    """คลังภาพที่อัปโหลดในเซสชันปัจจุบัน (ไม่หายเมื่อเปลี่ยนแท็บ แต่ไม่ใช่คลังถาวร)."""
    if "uploaded_assets" not in st.session_state:
        st.session_state["uploaded_assets"] = {"Animals": {}, "Fruits": {}, "Vehicles": {}, "Objects": {}, "General": {}}
    return st.session_state["uploaded_assets"]


def _normalise_asset_key(value):
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


def _uploaded_asset_names(category):
    store = _uploaded_asset_store()
    names = []
    for group in (category, "General"):
        names.extend(store.get(group, {}).keys())
    return names


def _find_uploaded_image(name):
    target = _normalise_asset_key(name)
    store = _uploaded_asset_store()
    for group in ("Animals", "Fruits", "Vehicles", "Objects", "General"):
        for label, raw in store.get(group, {}).items():
            if _normalise_asset_key(label) == target:
                try:
                    with Image.open(io.BytesIO(raw)) as source:
                        return source.convert("RGBA").copy()
                except Exception:
                    continue
    return None


def get_local_items(category):
    """อ่านชื่อและไฟล์ภาพจาก assets/<category>; หากไม่มีให้ใช้คำศัพท์สำรอง."""
    folder_map = {
        "Animals": ("animals", "Animals"),
        "Fruits": ("fruits", "Fruits"),
        "Vehicles": ("vehicles", "Vehicles"),
        "Objects": ("objects", "Objects"),
    }
    items = []
    for folder_name in folder_map.get(category, ()):
        folder = Path("assets") / folder_name
        if folder.is_dir():
            for file_path in folder.iterdir():
                if file_path.is_file() and file_path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS:
                    items.append(_clean_item_name(file_path))
    items.extend(_uploaded_asset_names(category))
    # ใช้ภาพที่ผู้ใช้อัปโหลดร่วมกับคลังคำศัพท์เริ่มต้น เพื่อให้เลือกธีมได้หลากหลาย
    return sorted(set(items)) if items else list(CATEGORY_TERMS.get(category, []))


def get_web_items(category):
    if category == "Mixed":
        return (CATEGORY_TERMS["Animals"] + CATEGORY_TERMS["Fruits"] +
                CATEGORY_TERMS["Vehicles"] + CATEGORY_TERMS["Objects"])
    return list(CATEGORY_TERMS.get(category, []))


# ภาพวาดสำรองที่มีอยู่ในไฟล์นี้ (คำศัพท์อื่นใช้ภาพลูกบอลเป็น fallback)
ICON_FUNCTIONS = {
    "cat": draw_cat_icon, "dog": draw_dog_icon, "rabbit": draw_rabbit_icon,
    "fish": draw_fish_icon, "apple": draw_apple_icon, "orange": draw_orange_icon,
    "strawberry": draw_strawberry_icon, "pear": draw_pear_icon,
    "pencil": draw_pencil_icon, "book": draw_book_icon,
    "backpack": draw_backpack_icon, "ball": draw_ball_icon,
}

def _find_local_image(name):
    target = re.sub(r"[^a-z0-9]+", "", str(name).lower())
    for folder in (Path("assets/animals"), Path("assets/fruits"),
                   Path("assets/vehicles"), Path("assets/objects"), Path("assets/images")):
        if folder.is_dir():
            for path in folder.iterdir():
                if path.is_file() and path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS:
                    stem = re.sub(r"[^a-z0-9]+", "", _clean_item_name(path).lower())
                    if stem == target:
                        return path
    return None

def create_icon(name, output_size=260):
    # 1) ใช้ภาพที่อัปโหลดผ่านหน้าแอปก่อน
    uploaded_icon = _find_uploaded_image(name)
    if uploaded_icon is not None:
        uploaded_icon.thumbnail((output_size, output_size), Image.Resampling.LANCZOS)
        return uploaded_icon

    # 2) ใช้ภาพในโฟลเดอร์ assets ของ GitHub
    local_path = _find_local_image(name)
    if local_path is not None:
        try:
            with Image.open(local_path) as source:
                icon = source.convert("RGBA")
                icon.thumbnail((output_size, output_size), Image.Resampling.LANCZOS)
                return icon.copy()
        except Exception:
            pass

    # 3) ค้นภาพจากผู้ให้บริการเว็บและ cache
    icon = _get_web_image(str(name), output_size)
    if icon is not None:
        return icon

    # 4) ใช้ภาพวาดสำรองในตัวโปรแกรม
    function = ICON_FUNCTIONS.get(str(name).lower(), draw_ball_icon)
    icon = function()
    icon.thumbnail((output_size, output_size), Image.Resampling.LANCZOS)
    return icon


VOCABULARY = {
    "Animals": get_web_items("Animals"),
    "Fruits": get_web_items("Fruits"),
    "Vehicles": get_web_items("Vehicles"),
    "Objects": get_web_items("Objects"),
}
VOCABULARY["Mixed"] = get_web_items("Mixed")


# =========================================================
# ส่วนหัวและส่วนท้าย
# =========================================================

def draw_header(page, draw, brand_name, title, subtitle):
    draw.text(
        (50, 38),
        brand_name,
        font=get_font(47, True),
        fill=BLACK,
    )
    draw.text(
        (90, 98),
        "— Learning —",
        font=get_font(25, True),
        fill=BLACK,
    )

    rounded_panel(draw, (490, 32, 940, 162), radius=28, width=4)
    draw.text((515, 58), "Name:", font=get_font(26, True), fill=BLACK)
    draw.line((610, 91, 900, 91), fill=BLACK, width=2)
    draw.text((515, 108), "Date:", font=get_font(26, True), fill=BLACK)
    draw.line((610, 141, 900, 141), fill=BLACK, width=2)

    mascot = create_icon("cat", 200)
    paste_icon(page, mascot, (990, 10, 1210, 195))

    draw_centered_text(
        draw,
        (285, 170, 970, 280),
        title,
        get_font(78, True),
    )
    draw_centered_text(
        draw,
        (270, 275, 985, 340),
        subtitle,
        get_font(36, True),
    )


def draw_footer(page, draw, page_number, total_pages):
    mascot = create_icon("rabbit", 155)
    paste_icon(page, mascot, (1015, 1510, 1195, 1670))

    footer = (
        f"Small Steps • Big Dreams   |   "
        f"Page {page_number} of {total_pages}"
    )
    draw_centered_text(
        draw,
        (190, 1670, 1050, 1730),
        footer,
        get_font(23, True),
    )


# =========================================================
# กิจกรรมภาษาอังกฤษ
# =========================================================

def create_english_page(
    brand_name,
    custom_title,
    pool,
    selected_letter,
    page_number,
    total_pages,
    rotate_letters,
):
    page = Image.new("RGB", (PAGE_WIDTH, PAGE_HEIGHT), WHITE)
    draw = ImageDraw.Draw(page)

    available_letters = sorted(
        set(word[0].upper() for word in pool)
    )
    if rotate_letters:
        letter = available_letters[
            (page_number - 1) % len(available_letters)
        ]
    else:
        letter = selected_letter.upper()

    rng = random.Random(page_number * 101)
    matching = [i for i in pool if i[0].upper() == letter]
    if not matching:
        matching = [
            i for i in VOCABULARY["Mixed"] if i[0].upper() == letter
        ]
    focus_word = rng.choice(matching) if matching else rng.choice(pool)

    distractors = [
        i for i in VOCABULARY["Mixed"] if i[0].upper() != letter
    ]
    rng.shuffle(distractors)
    picture_items = [focus_word] + distractors[:5]
    rng.shuffle(picture_items)

    title = custom_title.strip() or "Alphabet Adventure"
    subtitle = f"Let's learn the letter {letter}!"
    draw_header(page, draw, brand_name, title, subtitle)

    rounded_panel(draw, (48, 195, 270, 340), radius=55, width=4)
    draw_centered_text(
        draw,
        (48, 195, 270, 340),
        f"{letter} is for...",
        get_font(29, True),
    )
    draw_tracing_text(page, (1020, 190), letter, 125, spacing=6)

    # กิจกรรม 1
    rounded_panel(draw, (40, 365, 610, 845), radius=24, width=4)
    activity_badge(draw, 55, 380, 1)
    draw.text(
        (115, 385),
        f"Trace the letter {letter}.",
        font=get_font(28, True),
        fill=BLACK,
    )
    for line_y in [455, 610, 630, 785]:
        draw_dashed_line(draw, (65, line_y), (585, line_y))

    for x, y in [
        (85, 465),
        (225, 465),
        (365, 465),
        (495, 465),
        (85, 640),
        (225, 640),
        (365, 640),
        (495, 640),
    ]:
        draw_tracing_text(page, (x, y), letter, 100, spacing=5)

    # กิจกรรม 2
    rounded_panel(draw, (630, 365, 1200, 845), radius=24, width=4)
    activity_badge(draw, 645, 380, 2)
    draw.text(
        (705, 385),
        f"Color picture(s) that start with {letter}.",
        font=get_font(22, True),
        fill=BLACK,
    )

    for word, box in zip(
        picture_items,
        [
            (650, 455, 825, 635),
            (835, 455, 1010, 635),
            (1020, 455, 1190, 635),
            (650, 640, 825, 820),
            (835, 640, 1010, 820),
            (1020, 640, 1190, 820),
        ],
    ):
        icon = create_icon(word, 125)
        paste_icon(page, icon, (box[0] + 15, box[1], box[2] - 15, box[3] - 38))
        draw_centered_text(
            draw,
            (box[0], box[3] - 42, box[2], box[3]),
            word,
            get_font(20, True),
        )

    # กิจกรรม 3
    rounded_panel(draw, (40, 865, 610, 1335), radius=24, width=4)
    activity_badge(draw, 55, 880, 3)
    draw.text(
        (115, 885),
        "Match the pictures to the words.",
        font=get_font(24, True),
        fill=BLACK,
    )

    matching_items = rng.sample(VOCABULARY["Mixed"], 4)
    matching_words = list(matching_items)
    rng.shuffle(matching_words)

    for index, item in enumerate(matching_items):
        row_y = 955 + index * 88
        icon = create_icon(item, 88)
        paste_icon(page, icon, (65, row_y, 205, row_y + 78))
        draw.ellipse((250, row_y + 34, 262, row_y + 46), fill=BLACK)
        draw.ellipse((390, row_y + 34, 402, row_y + 46), fill=BLACK)
        rounded_panel(draw, (425, row_y + 5, 585, row_y + 75), radius=14, width=3)
        draw_centered_text(
            draw,
            (425, row_y + 5, 585, row_y + 75),
            matching_words[index],
            get_font(20, True),
        )

    # กิจกรรม 4
    rounded_panel(draw, (630, 865, 1200, 1335), radius=24, width=4)
    activity_badge(draw, 645, 880, 4)
    draw.text(
        (705, 885),
        f"Circle the {letter} and {letter.lower()}.",
        font=get_font(27, True),
        fill=BLACK,
    )

    distractor_letters = [
        c
        for c in string.ascii_letters
        if c.lower() != letter.lower()
    ]
    choices = [letter] * 4 + [letter.lower()] * 4 + rng.sample(distractor_letters, 12)
    rng.shuffle(choices)

    for index, character in enumerate(choices):
        row, column = index // 5, index % 5
        x, y = 675 + column * 105, 975 + row * 78
        draw_centered_text(
            draw,
            (x, y, x + 75, y + 65),
            character,
            get_font(43, True),
        )

    # กิจกรรม 5
    rounded_panel(draw, (40, 1355, 990, 1658), radius=24, width=4)
    activity_badge(draw, 55, 1370, 5)
    draw.text((115, 1375), "Write the word.", font=get_font(28, True), fill=BLACK)
    focus_icon = create_icon(focus_word, 180)
    paste_icon(page, focus_icon, (65, 1450, 230, 1625))
    draw.line((250, 1465, 950, 1465), fill=GRAY, width=2)
    draw_dashed_line(draw, (250, 1530), (950, 1530))
    draw.line((250, 1600, 950, 1600), fill=GRAY, width=2)
    draw.text((285, 1480), focus_word, font=get_font(56, True), fill=(185, 185, 185))

    draw_footer(page, draw, page_number, total_pages)
    return page


# =========================================================
# กิจกรรมคณิตศาสตร์
# =========================================================

def create_math_page(
    brand_name,
    custom_title,
    pool,
    start_number,
    page_number,
    total_pages,
    rotate_numbers,
):
    page = Image.new("RGB", (PAGE_WIDTH, PAGE_HEIGHT), WHITE)
    draw = ImageDraw.Draw(page)

    if rotate_numbers:
        target_number = ((start_number + page_number - 2) % 10) + 1
    else:
        target_number = start_number

    rng = random.Random(page_number * 503)
    focus_word = rng.choice(pool)

    title = custom_title.strip() or "Number Adventure"
    subtitle = f"Let's learn the number {target_number}!"
    draw_header(page, draw, brand_name, title, subtitle)

    rounded_panel(draw, (48, 195, 270, 340), radius=55, width=4)
    draw_centered_text(
        draw,
        (48, 195, 270, 340),
        f"Count to {target_number}",
        get_font(29, True),
    )
    draw_tracing_text(page, (1020, 190), str(target_number), 125, spacing=6)

    # กิจกรรม 1
    rounded_panel(draw, (40, 365, 610, 845), radius=24, width=4)
    activity_badge(draw, 55, 380, 1)
    draw.text(
        (115, 385),
        f"Trace the number {target_number}.",
        font=get_font(28, True),
        fill=BLACK,
    )
    for line_y in [455, 610, 630, 785]:
        draw_dashed_line(draw, (65, line_y), (585, line_y))

    for position in [
        (100, 465),
        (260, 465),
        (420, 465),
        (100, 640),
        (260, 640),
        (420, 640),
    ]:
        draw_tracing_text(page, position, str(target_number), 105, spacing=5)

    # กิจกรรม 2
    rounded_panel(draw, (630, 365, 1200, 845), radius=24, width=4)
    activity_badge(draw, 645, 380, 2)
    draw.text(
        (705, 385),
        "Count the pictures and write the number.",
        font=get_font(21, True),
        fill=BLACK,
    )

    count_values = rng.sample(range(1, 7), 3)
    for row_index, count in enumerate(count_values):
        y = 465 + row_index * 118
        item = rng.choice(pool)
        for icon_index in range(count):
            icon = create_icon(item, 60)
            x = 660 + icon_index * 65
            paste_icon(page, icon, (x, y, x + 58, y + 65))
        draw.text((1080, y + 10), "=", font=get_font(34, True), fill=BLACK)
        draw.rounded_rectangle((1130, y, 1180, y + 55), radius=8, outline=BLACK, width=3)

    # กิจกรรม 3
    rounded_panel(draw, (40, 865, 610, 1335), radius=24, width=4)
    activity_badge(draw, 55, 880, 3)
    draw.text(
        (115, 885),
        "Match each group to the number.",
        font=get_font(24, True),
        fill=BLACK,
    )

    quantities = rng.sample(range(1, 6), 4)
    number_choices = list(quantities)
    rng.shuffle(number_choices)

    for index, quantity in enumerate(quantities):
        row_y = 960 + index * 88
        item = rng.choice(pool)
        for icon_index in range(quantity):
            icon = create_icon(item, 44)
            x = 65 + icon_index * 40
            paste_icon(page, icon, (x, row_y, x + 40, row_y + 55))
        draw.ellipse((280, row_y + 25, 292, row_y + 37), fill=BLACK)
        draw.ellipse((390, row_y + 25, 402, row_y + 37), fill=BLACK)
        rounded_panel(draw, (445, row_y, 565, row_y + 65), radius=14, width=3)
        draw_centered_text(
            draw,
            (445, row_y, 565, row_y + 65),
            number_choices[index],
            get_font(31, True),
        )

    # กิจกรรม 4
    rounded_panel(draw, (630, 865, 1200, 1335), radius=24, width=4)
    activity_badge(draw, 645, 880, 4)
    draw.text(
        (705, 885),
        f"Circle every number {target_number}.",
        font=get_font(27, True),
        fill=BLACK,
    )

    choices = [target_number] * 8
    while len(choices) < 20:
        val = rng.randint(1, 10)
        if val != target_number:
            choices.append(val)
    rng.shuffle(choices)

    for index, value in enumerate(choices):
        row, column = index // 5, index % 5
        x, y = 675 + column * 105, 975 + row * 78
        draw_centered_text(
            draw,
            (x, y, x + 75, y + 65),
            value,
            get_font(43, True),
        )

    # กิจกรรม 5
    rounded_panel(draw, (40, 1355, 990, 1658), radius=24, width=4)
    activity_badge(draw, 55, 1370, 5)
    draw.text((115, 1375), "Write the number.", font=get_font(28, True), fill=BLACK)
    focus_icon = create_icon(focus_word, 150)
    for index in range(min(target_number, 5)):
        x = 65 + index * 70
        paste_icon(page, focus_icon.copy(), (x, 1465, x + 65, 1540))

    draw.line((430, 1465, 950, 1465), fill=GRAY, width=2)
    draw_dashed_line(draw, (430, 1530), (950, 1530))
    draw.line((430, 1600, 950, 1600), fill=GRAY, width=2)
    draw.text((480, 1480), str(target_number), font=get_font(70, True), fill=(185, 185, 185))

    draw_footer(page, draw, page_number, total_pages)
    return page


# =========================================================
# ควบคุมการสร้างหน้า
# =========================================================

def build_page(
    subject,
    brand_name,
    custom_title,
    category,
    selected_letter,
    start_number,
    page_number,
    total_pages,
    rotate_content,
    difficulty="Within 20",
    artwork_mode="Black & White",
):
    if subject == "Math Detectives":
        detective_page, _case = create_detective_page(brand_name, custom_title, category, page_number, total_pages, difficulty, artwork_mode)
        return detective_page
    # อ่านภาพจากโฟลเดอร์ใหม่ทุกครั้ง เพื่อให้เพิ่มภาพแล้วใช้งานได้ทันที
    VOCABULARY["Animals"] = get_local_items("Animals")
    VOCABULARY["Fruits"] = get_local_items("Fruits")
    VOCABULARY["Vehicles"] = get_local_items("Vehicles")
    VOCABULARY["Objects"] = get_local_items("Objects")
    VOCABULARY["Mixed"] = (VOCABULARY["Animals"] + VOCABULARY["Fruits"] + VOCABULARY["Vehicles"] + VOCABULARY["Objects"])
    pool = VOCABULARY.get(category, [])
    if not pool:
        pool = VOCABULARY["Mixed"]
    if subject == "English - Alphabet":
        return create_english_page(
            brand_name,
            custom_title,
            pool,
            selected_letter,
            page_number,
            total_pages,
            rotate_content,
        )
    return create_math_page(
        brand_name,
        custom_title,
        pool,
        start_number,
        page_number,
        total_pages,
        rotate_content,
    )



# =========================================================
# V4.2 — Math Detectives engine (clue-driven, validated)
# =========================================================
DETECTIVE_POOLS = {
    "Animals": [("cows", "chickens", "ducks"), ("cats", "dogs", "rabbits"), ("lions", "zebras", "monkeys"), ("fish", "frogs", "turtles")],
    "Fruits": [("apples", "oranges", "bananas"), ("pears", "peaches", "plums"), ("grapes", "cherries", "strawberries"), ("lemons", "limes", "mangos")],
    "Vehicles": [("cars", "buses", "trucks"), ("bikes", "scooters", "cars"), ("trains", "buses", "taxis"), ("boats", "ships", "canoes")],
    "Objects": [("pencils", "pens", "erasers"), ("cups", "plates", "bowls"), ("books", "magazines", "newspapers"), ("balls", "dolls", "blocks")],
    "Mixed": [("cookies", "cupcakes", "donuts"), ("stars", "planets", "moons"), ("trees", "flowers", "mushrooms"), ("seashells", "crabs", "starfish")]
}


def make_detective_case(page_number, category="Mixed", difficulty="Within 20"):
    """สร้างโจทย์แบบมีความสัมพันธ์ทางคณิตศาสตร์ และตรวจสอบคำตอบก่อนส่งไปวาด"""
    rng = random.Random(8400 + int(page_number) * 7919)
    pool = DETECTIVE_POOLS.get(category, DETECTIVE_POOLS["Mixed"])
    names = rng.choice(pool)
    max_base = 20 if difficulty == "Within 20" else 10
    base = rng.randint(4, max_base)
    d1 = rng.randint(1, min(5, max(1, max_base - base)))
    second = base + d1
    d2 = rng.randint(1, min(5, max(1, second - 1)))
    third = second - d2
    values = [base, second, third]
    assert 1 <= third <= second <= max_base and second > base
    assert second == base + d1 and third == second - d2
    return {
        "items": names, "values": values, "delta1": d1, "delta2": d2,
        "total": sum(values), "difficulty": difficulty,
    }


def create_detective_page(brand_name, custom_title, category, page_number, total_pages, difficulty="Within 20", artwork_mode="Black & White"):
    page = Image.new("RGB", (PAGE_WIDTH, PAGE_HEIGHT), (255, 253, 246))
    draw = ImageDraw.Draw(page)
    case = make_detective_case(page_number, category, difficulty)
    a, b, c = case["items"]
    va, vb, vc = case["values"]
    title = custom_title.strip() or "Math Detectives"
    # Header with detective theme
    draw.rounded_rectangle((35, 28, 1205, 330), radius=32, fill=(255, 255, 255), outline=BLACK, width=5)
    draw.rounded_rectangle((55, 48, 245, 112), radius=16, fill=BLACK)
    draw_centered_text(draw, (55, 48, 245, 112), f"CASE #{page_number}", get_font(32, True), WHITE)
    draw_centered_text(draw, (270, 38, 1000, 160), title.upper(), get_font(76, True))
    draw_centered_text(draw, (190, 170, 1050, 230), "Read the clues carefully and solve the mystery!", get_font(31, True))
    draw.text((880, 65), "Name:", font=get_font(25, True), fill=BLACK)
    draw.line((970, 100, 1170, 100), fill=BLACK, width=2)
    draw.text((880, 125), "Date:", font=get_font(25, True), fill=BLACK)
    draw.line((970, 160, 1170, 160), fill=BLACK, width=2)
    # panels
    rounded_panel(draw, (45, 365, 610, 1435), radius=30, width=5)
    rounded_panel(draw, (635, 365, 1195, 1435), radius=30, width=5)
    draw.rounded_rectangle((165, 340, 490, 415), radius=20, fill=(70, 49, 29), outline=BLACK, width=2)
    draw_centered_text(draw, (165, 340, 490, 415), "THE CLUES", get_font(37, True), WHITE)
    draw.rounded_rectangle((760, 340, 1070, 415), radius=20, fill=(245, 207, 110), outline=BLACK, width=2)
    draw_centered_text(draw, (760, 340, 1070, 415), "THE MYSTERY", get_font(35, True))
    clue_texts = [f"There are {va} {a}.", f"There are {case['delta1']} more {b} than {a}.", f"There are {case['delta2']} less {c} than {b}."]
    clue_y = [475, 790, 1105]
    for i, (txt, y, word) in enumerate(zip(clue_texts, clue_y, case["items"])):
        activity_badge(draw, 75, y+15, i+1)
        icon = create_icon(word.rstrip('s'), 155)
        paste_icon(page, icon, (145, y-10, 310, y+190))
        # wrapped clue text
        words=txt.split(); lines=[]; current=''
        for w in words:
            test=(current+' '+w).strip()
            if draw.textbbox((0,0),test,font=get_font(31,True))[2] > 260 and current:
                lines.append(current); current=w
            else: current=test
        if current: lines.append(current)
        for j,line in enumerate(lines[:4]): draw.text((325,y+22+j*48),line,font=get_font(30,True),fill=BLACK)
        if i < 2: draw_dashed_line(draw,(75,y+260),(575,y+260),dash_length=12,gap=9,width=3)
    questions=[f"How many {b} are there?",f"How many {c} are there?","How many in all?"]
    answer_values=[vb,vc,case['total']]
    for i,(q,y,val) in enumerate(zip(questions,[485,790,1095],answer_values)):
        draw.ellipse((675,y+8,735,y+68),fill=(245,207,110),outline=BLACK,width=3)
        draw_centered_text(draw,(675,y+8,735,y+68),str(i+1),get_font(32,True))
        # question wrap
        qwords=q.split(); lines=[]; current=''
        for w in qwords:
            test=(current+' '+w).strip()
            if draw.textbbox((0,0),test,font=get_font(30,True))[2] > 250 and current:
                lines.append(current); current=w
            else: current=test
        if current: lines.append(current)
        for j,line in enumerate(lines): draw.text((755,y+4+j*48),line,font=get_font(30,True),fill=BLACK)
        draw.rounded_rectangle((1035,y-5,1155,y+125),radius=20,outline=BLACK,width=3)
        draw_dashed_line(draw,(650,y+165),(1175,y+165),dash_length=12,gap=8,width=2)
        draw.text((1040,y+132),"answer",font=get_font(20,True),fill=BLACK)
    # Detective tip footer
    draw.rounded_rectangle((75,1480,1165,1665),radius=24,fill=(255,255,255),outline=BLACK,width=3)
    draw.text((115,1500),"DETECTIVE TIP",font=get_font(31,True),fill=BLACK)
    draw.text((115,1550),"Read each clue carefully. Use the information to find the missing numbers!",font=get_font(25,True),fill=BLACK)
    draw_centered_text(draw,(790,1600,1135,1650),f"{brand_name}",get_font(24,True))
    draw_centered_text(draw,(250,1680,1000,1730),f"Math Detectives  •  Case {page_number} of {total_pages}",get_font(23,True))
    return page, case


def create_detective_answer_key(brand_name, custom_title, category, total_pages, difficulty="Within 20"):
    """สร้างเฉลยหลายหน้า รองรับชุดใบงานได้ถึง 200 หน้า"""
    pages=[]
    for batch_start in range(1, total_pages + 1, 30):
        page=Image.new("RGB",(PAGE_WIDTH,PAGE_HEIGHT),WHITE); draw=ImageDraw.Draw(page)
        draw_centered_text(draw,(70,45,1170,155),"MATH DETECTIVES — ANSWER KEY",get_font(54,True))
        draw_centered_text(draw,(100,155,1140,220),brand_name,get_font(28,True))
        headers=["CASE","QUESTION 1","QUESTION 2","TOTAL"]
        xs=[80,300,560,820,1150]
        for i,h in enumerate(headers):
            draw.rectangle((xs[i],270,xs[i+1],345),outline=BLACK,width=3,fill=(245,235,210))
            draw_centered_text(draw,(xs[i],270,xs[i+1],345),h,get_font(23,True))
        batch_end=min(total_pages,batch_start+29)
        for row,n in enumerate(range(batch_start,batch_end+1)):
            case=make_detective_case(n,category,difficulty); top=350+row*42
            vals=[str(n),str(case['values'][1]),str(case['values'][2]),str(case['total'])]
            for i,v in enumerate(vals):
                draw.rectangle((xs[i],top,xs[i+1],top+42),outline=LIGHT_GRAY,width=2)
                draw_centered_text(draw,(xs[i],top,xs[i+1],top+42),v,get_font(22,True))
        draw_centered_text(draw,(250,1680,1000,1730),f"Answer Key  •  Cases {batch_start}–{batch_end}",get_font(23,True))
        pages.append(page)
    return pages


def create_pdf(
    subject,
    brand_name,
    custom_title,
    category,
    selected_letter,
    start_number,
    total_pages,
    rotate_content,
    paper_size,
    artwork_mode="Black & White",
    progress_bar=None,
    status_box=None,
    difficulty="Within 20",
    include_answer_key=False,
):
    pdf_buffer = io.BytesIO()
    pdf_page_size = A4 if paper_size == "A4" else letter
    pdf = canvas.Canvas(pdf_buffer, pagesize=pdf_page_size, pageCompression=1)
    pdf_width, pdf_height = pdf_page_size

    for page_number in range(1, total_pages + 1):
        if status_box is not None:
            status_box.info(f"กำลังสร้างหน้า {page_number} จาก {total_pages}")

        worksheet = build_page(
            subject,
            brand_name,
            custom_title,
            category,
            selected_letter,
            start_number,
            page_number,
            total_pages,
            rotate_content,
            difficulty=difficulty,
            artwork_mode=artwork_mode,
        )

        rendered_page = worksheet.convert("L") if artwork_mode == "Black & White" else worksheet.convert("RGB")
        page_buffer = io.BytesIO()
        rendered_page.save(
            page_buffer,
            format="JPEG",
            quality=93,
            optimize=True,
            progressive=True,
            dpi=(150, 150),
        )
        page_buffer.seek(0)

        pdf.drawImage(
            ImageReader(page_buffer),
            0,
            0,
            width=pdf_width,
            height=pdf_height,
            preserveAspectRatio=True,
            mask="auto",
        )
        pdf.showPage()

        worksheet.close()
        rendered_page.close()
        page_buffer.close()

        if progress_bar is not None:
            progress_bar.progress(page_number / total_pages)

    if include_answer_key and subject == "Math Detectives":
        for key_page in create_detective_answer_key(brand_name, custom_title, category, total_pages, difficulty):
            key_buffer = io.BytesIO()
            key_page.save(key_buffer, format="JPEG", quality=93, optimize=True)
            key_buffer.seek(0)
            pdf.drawImage(ImageReader(key_buffer), 0, 0, width=pdf_width, height=pdf_height, preserveAspectRatio=True, mask="auto")
            pdf.showPage()
            key_page.close(); key_buffer.close()
    pdf.save()
    pdf_buffer.seek(0)
    return pdf_buffer.getvalue()



# =========================================================
# Happy Paws Factory V3 — Web UI
# =========================================================
st.set_page_config(page_title="Happy Paws Factory V4.2", page_icon="🐾", layout="wide", initial_sidebar_state="expanded")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Nunito:wght@400;600;700;800;900&display=swap');
html, body, [class*="css"] {font-family:'Nunito',sans-serif;}
.stApp {background:linear-gradient(135deg,#fffaf1 0%,#f4f7ff 52%,#f8f2ff 100%);}
.block-container {padding-top:1.5rem;max-width:1450px;}
.hero {background:linear-gradient(120deg,#28233f,#51466f 58%,#8b719d);padding:30px 34px;border-radius:26px;color:white;box-shadow:0 12px 35px #30234a22;margin-bottom:22px;}
.hero h1 {color:white;font-size:2.25rem;font-weight:900;margin:0;} .hero p {color:#f4edf9;font-size:1rem;margin:.35rem 0 0;}
div[data-testid="stMetric"] {background:#ffffffd9;border:1px solid #ece5f3;padding:16px;border-radius:18px;box-shadow:0 5px 18px #30234a0c;}
.stTabs [data-baseweb="tab-list"] {gap:10px;} .stTabs [data-baseweb="tab"] {background:#ffffffc9;border-radius:12px 12px 0 0;padding:12px 18px;font-weight:800;}
.stButton>button, .stDownloadButton>button {border-radius:13px;font-weight:800;min-height:46px;}
section[data-testid="stSidebar"] {background:#f2eef8;}
div[data-testid="stAlert"] {border-radius:14px;}
</style>
<div class="hero"><h1>🐾 Happy Paws Factory <span style="font-size:.58em;opacity:.8">V4.2</span></h1><p>Worksheet Studio · Math Detectives · Image Library · Print-ready PDF for Happy Paws Learning</p></div>
""", unsafe_allow_html=True)

with st.sidebar:
    st.header("Worksheet Settings")

    st.subheader("Image providers")
    secret_unsplash = ""
    try:
        secret_unsplash = str(st.secrets.get("UNSPLASH_ACCESS_KEY", "")).strip()
    except Exception:
        secret_unsplash = ""
    unsplash_default = st.session_state.get("unsplash_key") or secret_unsplash or DEFAULT_UNSPLASH_KEY
    st.session_state["unsplash_key"] = st.text_input(
        "Unsplash Access Key", type="password", value=unsplash_default,
        help="Optional. The built-in illustrations work without an API key."
    )
    st.session_state["pexels_key"] = st.text_input(
        "Pexels API Key", type="password", value=st.session_state.get("pexels_key", "")
    )
    st.session_state["pixabay_key"] = st.text_input(
        "Pixabay API Key", type="password", value=st.session_state.get("pixabay_key", "")
    )

    st.subheader("Brand & worksheet")
    brand_name = st.text_input("Store / Brand", value="Happy Paws Learning")
    custom_title = st.text_input("Worksheet title", value="Kindergarten Math Worksheets")
    subject = st.selectbox("Worksheet type", ["Math - Counting", "English - Alphabet", "Math Detectives"], help="Math Detectives uses three linked clues and generates verified answers.")
    difficulty = st.selectbox("Detective difficulty", ["Within 10", "Within 20"], index=1, disabled=(subject != "Math Detectives"))
    include_answer_key = st.checkbox("Add answer key as the final page", value=True, disabled=(subject != "Math Detectives"))
    category = st.selectbox("Illustration theme", ["Animals", "Fruits", "Vehicles", "Objects", "Mixed"])
    artwork_mode = st.selectbox("Artwork style", ["Mixed Color", "Black & White"])
    st.caption("Mixed Color keeps full-color artwork. Black & White converts pages for economical printing.")

    if subject == "English - Alphabet":
        available_letters = sorted(set(item[0].upper() for item in VOCABULARY.get(category, []) if item)) or ["A"]
        selected_letter = st.selectbox("Starting letter", available_letters)
        start_number = 1
        rotate_content = st.checkbox("Rotate letter on each page", value=True)
    elif subject == "Math - Counting":
        start_number = st.number_input("Starting number", min_value=1, max_value=10, value=1, step=1)
        selected_letter = "A"
        rotate_content = st.checkbox("Rotate number on each page", value=True)
    else:
        start_number = 1; selected_letter = "A"; rotate_content = True

    total_pages = st.number_input("Number of pages", min_value=1, max_value=200, value=20, step=1)
    paper_size = st.selectbox("Paper size", ["US Letter", "A4"], index=0)

# ให้ภาพจากเว็บเป็นภาพสีในโหมดสี และแปลงเป็นลายเส้นเมื่อเลือกขาวดำ
st.session_state["web_line_art"] = artwork_mode == "Black & White"

st.markdown("### Production workspace")
c1, c2, c3 = st.columns(3)
c1.metric("Maximum batch size", "200 pages")
c2.metric("Paper format", paper_size)
c3.metric("Worksheet engine", "Math Detectives" if subject == "Math Detectives" else "Core Worksheets")

if not any(st.session_state.get(k, "") for k in ("unsplash_key", "pexels_key", "pixabay_key")):
    st.info("No image API key is required to start. Built-in illustrations are available; connect an image provider later for more variety.")

tab_assets, tab_preview, tab_generate, tab_roadmap = st.tabs(["🖼️ Image Library", "Preview", "Generate PDF", "V4 Roadmap"])

with tab_assets:
    st.subheader("คลังภาพประกอบของ Happy Paws")
    st.write("อัปโหลดภาพ PNG, JPG หรือ WEBP แล้วระบบจะนำไปใช้กับใบงานตามชื่อไฟล์โดยอัตโนมัติ")
    st.info("ตัวอย่าง: อัปโหลดไฟล์ชื่อ cat.png ในหมวด Animals ระบบจะจับคู่กับคำว่า cat ในใบงานให้เอง")
    asset_category = st.selectbox("เลือกหมวดภาพที่จะอัปโหลด", ["Animals", "Fruits", "Vehicles", "Objects", "General"], key="asset_upload_category")
    uploaded_files = st.file_uploader(
        "เลือกภาพได้หลายไฟล์พร้อมกัน", type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True, key="asset_uploader_v41"
    )
    if uploaded_files:
        store = _uploaded_asset_store()
        added = 0
        for uploaded_file in uploaded_files:
            try:
                raw = uploaded_file.getvalue()
                with Image.open(io.BytesIO(raw)) as check_image:
                    check_image.verify()
                label = Path(uploaded_file.name).stem.replace("_", " ").replace("-", " ").strip()
                if label:
                    store[asset_category][label] = raw
                    added += 1
            except Exception:
                st.warning(f"ข้ามไฟล์ {uploaded_file.name}: ไม่ใช่ไฟล์ภาพที่อ่านได้")
        if added:
            st.success(f"รับภาพแล้ว {added} ไฟล์ในหมวด {asset_category}")
            VOCABULARY[asset_category if asset_category != "General" else "Mixed"] = get_local_items(asset_category) if asset_category != "General" else get_web_items("Mixed")
    current_store = _uploaded_asset_store()
    total_uploaded = sum(len(group) for group in current_store.values())
    st.metric("ภาพที่อัปโหลดในเซสชันนี้", total_uploaded)
    for group_name in ("Animals", "Fruits", "Vehicles", "Objects", "General"):
        group_items = current_store.get(group_name, {})
        if group_items:
            with st.expander(f"{group_name} — {len(group_items)} ภาพ", expanded=(group_name == asset_category)):
                cols = st.columns(4)
                for index, (label, raw) in enumerate(group_items.items()):
                    with cols[index % 4]:
                        st.image(raw, caption=label, use_container_width=True)
    st.caption("หมายเหตุ: ภาพที่อัปโหลดในหน้านี้เก็บไว้ในเซสชันปัจจุบันของ Streamlit เท่านั้น หากปิดเซสชันหรือแอปเริ่มใหม่อาจต้องอัปโหลดใหม่ หากต้องการเก็บถาวร ให้อัปโหลดไฟล์ลง GitHub ใน assets/ หมวดที่ตรงกัน")

with tab_preview:
    st.write("Preview the first worksheet page before producing the full set.")
    with st.spinner("Creating preview..."):
        preview = build_page(
            subject, brand_name, custom_title, category, selected_letter,
            int(start_number), 1, int(total_pages), rotate_content, difficulty=difficulty, artwork_mode=artwork_mode
        )
    if artwork_mode == "Black & White":
        preview_display = preview.convert("L")
    else:
        preview_display = preview.convert("RGB")
    st.image(preview_display, caption="Page 1 preview", use_container_width=True)
    preview_buffer = io.BytesIO()
    preview_display.save(preview_buffer, format="PNG", optimize=True)
    st.download_button(
        "Download preview PNG", data=preview_buffer.getvalue(),
        file_name="happy_paws_v4_1_preview.png", mime="image/png"
    )
    preview.close()
    preview_display.close()
    preview_buffer.close()

with tab_generate:
    st.write(f"Ready to create **{int(total_pages)} pages** for **{brand_name}**.")
    st.info("Math Detectives สร้างคำใบ้แบบสัมพันธ์กัน ตรวจคำตอบทุกหน้า และเพิ่มเฉลยท้ายชุดได้เมื่อเลือก Answer Key")
    if st.button(f"Create {int(total_pages)}-page PDF", type="primary", use_container_width=True):
        progress_bar = st.progress(0)
        status_box = st.empty()
        try:
            pdf_bytes = create_pdf(
                subject, brand_name, custom_title, category, selected_letter,
                int(start_number), int(total_pages), rotate_content, paper_size,
                artwork_mode, progress_bar, status_box, difficulty=difficulty, include_answer_key=include_answer_key
            )
            st.session_state["worksheet_pdf"] = pdf_bytes
            st.session_state["worksheet_filename"] = f"happy_paws_v4_2_{'math_detectives' if subject == 'Math Detectives' else 'worksheets'}_{int(total_pages)}_pages.pdf"
            status_box.success(f"Finished: {int(total_pages)} pages.")
        except Exception as error:
            status_box.error(f"Could not create the PDF: {error}")
            st.exception(error)

    if "worksheet_pdf" in st.session_state:
        st.download_button(
            "⬇ Download worksheet PDF",
            data=st.session_state["worksheet_pdf"],
            file_name=st.session_state.get("worksheet_filename", "happy_paws_worksheets.pdf"),
            mime="application/pdf",
            use_container_width=True
        )

with tab_roadmap:
    st.markdown("""
    **V4.2 — Math Detectives milestone**
    - Added linked three-clue Math Detectives worksheet generator
    - Automatically validates all generated values and answer totals
    - Optional answer key page generated from the same case data
    - Select Animals, Fruits, Vehicles, Objects or Mixed themes
    - Choose difficulty within 10 or within 20

    **V4.1 — Image Library milestone**
    - อัปโหลดภาพหลายไฟล์ผ่านหน้าแอปได้
    - แสดงตัวอย่างภาพแยกตามหมวด
    - จับคู่ภาพกับคำศัพท์จากชื่อไฟล์
    - รองรับภาพใน GitHub assets และภาพจาก API
    - Web interface built with Streamlit
    - English alphabet and kindergarten counting worksheet generator
    - Animals, fruits, vehicles, objects and mixed themes
    - Color or black-and-white PDF export
    - US Letter and A4 output
    - Batch generation up to 200 pages
    - Unsplash-first image search with Pexels/Pixabay options from V2

    **Next milestones**
    1. Add/subtract/compare/missing-number activity templates
    2. Answer-key generation tied to each generated question
    3. TPT cover and preview-page generator
    4. Asset library manager with source/license metadata
    5. Save and reopen projects; export a complete TPT product ZIP
    """)
