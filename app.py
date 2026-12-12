from __future__ import annotations
import streamlit as st
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.colors import HexColor, white
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from PIL import Image, ImageOps, ImageDraw, ImageFont
from io import BytesIO
from pathlib import Path
import random, zipfile, re, json, hashlib
import fitz  # PyMuPDF: render the exact generated PDF pages as PNG previews

st.set_page_config(page_title='Happy Paws Factory | Ultimate Pro', page_icon='🐾', layout='wide')
BASE = Path(__file__).resolve().parent
ASSET = BASE / 'assets'
ASSET_CATEGORIES = {
    'Animals': ['animals', 'animal'],
    'Fruits': ['fruits', 'fruit'],
    'Vehicles': ['vehicles', 'vehicle'],
    'Objects': ['objects', 'images'],
    'Mixed': ['animals', 'fruits', 'vehicles', 'objects', 'images'],
}
IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.webp'}

INK = HexColor('#243746')
MUTED = HexColor('#617786')
PALE = HexColor('#F3F7FA')
BLUE = HexColor('#DCEEF7')
PINK = HexColor('#FCE7E7')
GREEN = HexColor('#E4F2E7')
PURPLE = HexColor('#EEE8FA')
CREAM = HexColor('#FFF3D6')

FRAME_OPTIONS = ['Rounded pastel', 'Double line', 'Dotted classroom', 'Bold badge', 'Minimal clean']

TEMPLATES = [
    ('Picture Grid', 'Six picture task cards', 'grid'),
    ('Number Train', 'Four connected train cars', 'train'),
    ('Ten-Frame Lab', 'Ten-frame counting stations', 'ten'),
    ('Find & Circle', 'Large picture hunt rows', 'hunt'),
    ('Number Path', 'Stepping-stone number trail', 'path'),
    ('Mini Quiz', 'Four multiple-choice panels', 'quiz'),
    ('Picture Groups', 'Compare picture groups', 'groups'),
    ('Task Ladder', 'Four rising challenge steps', 'ladder'),
    ('Match & Solve', 'Picture-to-equation matching', 'match'),
    ('Count & Color', 'Color-by-number style panels', 'color'),
    ('Missing Number', 'Equation puzzle strips', 'missing'),
    ('Number Bonds', 'Part-part-whole mats', 'bond'),
    ('Four Corners', 'Four large challenge zones', 'corners'),
    ('Spin & Solve', 'Spinner-inspired activity wheel', 'spin'),
    ('Picture Graph', 'Picture graph and questions', 'graph'),
    ('Sort & Classify', 'Sort picture groups', 'sort'),
    ('Number Detective', 'Clue cards and solve box', 'detective'),
    ('Domino Math', 'Domino-inspired equation tiles', 'domino'),
    ('Show Your Work', 'Large workspace with mini tasks', 'workspace'),
    ('Mixed Review', 'Mixed skill review board', 'review'),
]

MODES = ['Counting', 'Addition', 'Subtraction', 'Compare', 'Missing Numbers', 'Number Bonds']
MODE_LABEL = {
    'Counting': 'Count the pictures',
    'Addition': 'Add the groups',
    'Subtraction': 'Take away and solve',
    'Compare': 'Compare the numbers',
    'Missing Numbers': 'Find the missing number',
    'Number Bonds': 'Complete the number bond',
}


@st.cache_resource(show_spinner=False)
def get_font_options() -> dict[str, tuple[str, str]]:
    options: dict[str, tuple[str, str]] = {
        'Classic (Helvetica)': ('Helvetica', 'Helvetica-Bold'),
        'Serif': ('Times-Roman', 'Times-Bold'),
    }
    candidates = [
        ('DejaVu Sans', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
        ('Comic Neue', str(ASSET / 'fonts' / 'ComicNeue-Regular.ttf'), str(ASSET / 'fonts' / 'ComicNeue-Bold.ttf')),
    ]
    for label, reg_path, bold_path in candidates:
        if Path(reg_path).exists() and Path(bold_path).exists():
            try:
                key_r = f'HPF_R_{re.sub(r"[^A-Za-z0-9]", "_", label)}'
                key_b = f'HPF_B_{re.sub(r"[^A-Za-z0-9]", "_", label)}'
                pdfmetrics.registerFont(TTFont(key_r, reg_path))
                pdfmetrics.registerFont(TTFont(key_b, bold_path))
                options[label] = (key_r, key_b)
            except Exception:
                pass

    fonts_dir = ASSET / 'fonts'
    if fonts_dir.exists():
        for fp in sorted(fonts_dir.glob('*')):
            if fp.suffix.lower() not in {'.ttf', '.otf'}:
                continue
            if fp.stem in {'ComicNeue-Regular', 'ComicNeue-Bold'}:
                continue
            try:
                key = 'HPF_' + re.sub(r'[^A-Za-z0-9]', '_', fp.stem)
                pdfmetrics.registerFont(TTFont(key, str(fp)))
                options[fp.stem] = (key, key)
            except Exception:
                pass
    return options


def clean_name(s: str) -> str:
    return re.sub(r'[^A-Za-z0-9 _-]', '', Path(s).stem).replace('_', ' ').strip() or 'Picture'


def read_images(files) -> list[dict]:
    out = []
    for f in files or []:
        try:
            raw = f.getvalue()
            im = Image.open(BytesIO(raw))
            im.verify()
            im = Image.open(BytesIO(raw)).convert('RGBA')
            if im.width < 20 or im.height < 20:
                continue
            out.append({
                'name': clean_name(f.name),
                'raw': raw,
                'image': im,
                'hash': hashlib.sha1(raw).hexdigest(),
            })
        except Exception:
            pass
    return out


def load_local_images(category: str = 'Mixed') -> list[dict]:
    found = []
    seen = set()
    for folder in ASSET_CATEGORIES.get(category, ASSET_CATEGORIES['Mixed']):
        root = ASSET / folder
        if not root.exists():
            continue
        for path in sorted(root.rglob('*')):
            if not path.is_file() or path.suffix.lower() not in IMAGE_EXTS:
                continue
            try:
                raw = path.read_bytes()
                digest = hashlib.sha1(raw).hexdigest()
                if digest in seen:
                    continue
                im = Image.open(BytesIO(raw))
                im.verify()
                im = Image.open(BytesIO(raw)).convert('RGBA')
                if im.width < 20 or im.height < 20:
                    continue
                seen.add(digest)
                found.append({
                    'name': clean_name(path.name),
                    'raw': raw,
                    'image': im,
                    'hash': digest,
                    'source': str(path.relative_to(BASE)),
                })
            except Exception:
                continue
    return found


def combine_assets(uploaded, category: str):
    local = load_local_images(category)
    merged = []
    seen = set()
    for item in (uploaded or []) + local:
        if item['hash'] not in seen:
            merged.append(item)
            seen.add(item['hash'])
    return merged, local


def fit_image(c, asset, x, y, w, h, bw=False, font_pair=('Helvetica', 'Helvetica-Bold')):
    reg_font, _ = font_pair
    if w <= 2 or h <= 2:
        return
    try:
        im = Image.open(BytesIO(asset['raw'])).convert('RGBA')
        matte = Image.new('RGBA', im.size, (255, 255, 255, 255))
        matte.alpha_composite(im)
        im = matte.convert('RGB')
        if bw:
            im = ImageOps.grayscale(im).convert('RGB')
        iw, ih = im.size
        scale = min(w / iw, h / ih)
        dw, dh = iw * scale, ih * scale
        c.drawImage(ImageReader(im), x + (w - dw) / 2, y + (h - dh) / 2, dw, dh, mask='auto')
    except Exception:
        c.setStrokeColor(MUTED)
        c.rect(x, y, w, h, stroke=1, fill=0)
        c.setFont(reg_font, 7)
        c.drawCentredString(x + w / 2, y + h / 2, 'Image unavailable')


def text(c, s, x, y, size=10, bold=False, color=INK, align='left', font_pair=('Helvetica', 'Helvetica-Bold')):
    reg_font, bold_font = font_pair
    c.setFont(bold_font if bold else reg_font, size)
    c.setFillColor(color)
    s = str(s)
    if align == 'center':
        c.drawCentredString(x, y, s)
    elif align == 'right':
        c.drawRightString(x, y, s)
    else:
        c.drawString(x, y, s)


def rounded(c, x, y, w, h, fill=white, stroke=HexColor('#C9D7DF'), r=10, frame_style='Rounded pastel'):
    c.setFillColor(fill)
    c.setStrokeColor(stroke)
    if frame_style == 'Double line':
        c.setLineWidth(1.5)
        c.roundRect(x, y, w, h, r, fill=1, stroke=1)
        c.setLineWidth(0.55)
        c.roundRect(x + 4, y + 4, w - 8, h - 8, max(3, r - 3), fill=0, stroke=1)
    elif frame_style == 'Dotted classroom':
        c.setDash(2, 2)
        c.setLineWidth(1.2)
        c.roundRect(x, y, w, h, r, fill=1, stroke=1)
        c.setDash()
    elif frame_style == 'Bold badge':
        c.setLineWidth(2.2)
        c.roundRect(x, y, w, h, r, fill=1, stroke=1)
    elif frame_style == 'Minimal clean':
        c.setLineWidth(0.5)
        c.rect(x, y, w, h, fill=1, stroke=1)
    else:
        c.setLineWidth(1)
        c.roundRect(x, y, w, h, r, fill=1, stroke=1)


def draw_header(c, w, h, brand, title, mode, pno, total, layout, font_pair):
    _, bold_font = font_pair
    c.setFillColor(PALE)
    c.roundRect(28, h - 104, w - 56, 76, 12, fill=1, stroke=0)
    text(c, brand[:50], 42, h - 43, 8, True, MUTED, font_pair=font_pair)
    text(c, f'{pno:02d} / {total:02d}', w - 42, h - 43, 8, True, MUTED, 'right', font_pair=font_pair)

    t = title[:72]
    fs = 17
    while fs > 10 and pdfmetrics.stringWidth(t, bold_font, fs) > w - 90:
        fs -= 1
    text(c, t, 42, h - 66, fs, True, INK, font_pair=font_pair)
    text(c, f'{MODE_LABEL[mode]}  •  {layout}', 42, h - 88, 8, False, MUTED, font_pair=font_pair)

    c.setStrokeColor(HexColor('#D7E1E7'))
    c.line(32, 35, w - 32, 35)
    text(c, 'Name: __________________________________', 36, 20, 8, False, MUTED, font_pair=font_pair)
    text(c, 'Happy Paws Learning', w - 36, 20, 8, True, MUTED, 'right', font_pair=font_pair)


def make_detective_case(rng, limit):
    a = rng.randint(2, max(3, min(6, limit // 2 + 2)))
    add = rng.randint(1, min(3, max(1, limit - a)))
    b = a + add
    less = rng.randint(1, min(2, max(1, b - 1)))
    d = b - less
    return {
        'apple': a,
        'banana': b,
        'orange': d,
        'total': a + b + d,
        'clues': [
            f'There are {a} apples.',
            f'There are {add} more bananas than apples.',
            f'There is {less} fewer orange(s) than bananas.',
        ],
    }


def make_detective_pdf(page_count, brand, title, paper, bw, limit, font_pair, frame_style):
    size = A4 if paper == 'A4' else letter
    out = BytesIO()
    c = canvas.Canvas(out, pagesize=size)
    w, h = size
    answer = []
    for page in range(1, page_count + 1):
        rng = random.Random(314159 + page * 104729)
        draw_header(c, w, h, brand, title, 'Counting', page, page_count, 'Math Detectives', font_pair)
        text(c, 'READ THE CLUES. SOLVE EACH MYSTERY!', w / 2, h - 139, 12, True, INK, 'center', font_pair=font_pair)
        cases = []
        top = h - 164
        gap = 12
        card_h = (top - 58 - 3 * gap) / 4
        for i in range(4):
            case = make_detective_case(rng, limit)
            y = top - (i + 1) * card_h - i * gap
            rounded(c, 34, y, w - 68, card_h, white, HexColor('#BFCFD8'), 10, frame_style=frame_style)
            c.setFillColor([BLUE, GREEN, PINK, PURPLE][i % 4])
            c.circle(52, y + card_h - 17, 10, fill=1, stroke=0)
            text(c, str(i + 1), 52, y + card_h - 20, 8, True, INK, 'center', font_pair=font_pair)

            cy = y + card_h - 35
            for clue in case['clues']:
                text(c, '• ' + clue, 48, cy, 8, False, INK, font_pair=font_pair)
                cy -= 14

            labels = [('Apples', case['apple']), ('Bananas', case['banana']), ('Oranges', case['orange'])]
            sx = 48
            by = y + 30
            for j, (label, _) in enumerate(labels):
                xx = sx + j * ((w - 112) / 3)
                text(c, label, xx, by + 13, 8, True, MUTED, font_pair=font_pair)
                text(c, 'Count: ______', xx, by, 8, True, INK, font_pair=font_pair)
            text(c, 'TOTAL: __________', w - 48, y + 12, 9, True, INK, 'right', font_pair=font_pair)
            cases.append({
                'case': i + 1,
                'apples': case['apple'],
                'bananas': case['banana'],
                'oranges': case['orange'],
                'total': case['total'],
                'clues': case['clues'],
            })
        answer.append({'page': page, 'cases': cases})
        c.showPage()
    c.save()
    return out.getvalue(), answer


def make_detective_answer_pdf(answer_pages, brand, title, paper, font_pair):
    size = A4 if paper == 'A4' else letter
    out = BytesIO()
    c = canvas.Canvas(out, pagesize=size)
    w, h = size
    for start in range(0, len(answer_pages), 2):
        c.setFillColor(PALE)
        c.rect(0, h - 100, w, 100, fill=1, stroke=0)
        text(c, brand, 40, h - 43, 10, True, MUTED, font_pair=font_pair)
        text(c, 'Math Detectives — Answer Key', 40, h - 72, 16, True, INK, font_pair=font_pair)
        text(c, title[:65], w - 40, h - 52, 8, False, MUTED, 'right', font_pair=font_pair)
        y = h - 130
        for page in answer_pages[start:start + 2]:
            if y < 90:
                c.showPage()
                y = h - 60
            text(c, f"Page {page['page']}", 42, y, 10, True, INK, font_pair=font_pair)
            y -= 17
            for case in page['cases']:
                if y < 55:
                    c.showPage()
                    y = h - 60
                text(
                    c,
                    f"Case {case['case']}: Apples {case['apples']} | Bananas {case['bananas']} | Oranges {case['oranges']} | Total {case['total']}",
                    54,
                    y,
                    8,
                    False,
                    INK,
                    font_pair=font_pair,
                )
                y -= 13
            y -= 12
        c.showPage()
    c.save()
    return out.getvalue()


def _single_item(mode, limit, rng):
    if mode == 'Counting':
        return {'a': rng.randint(1, min(10, limit)), 'b': 0, 'ans': None, 'op': 'count'}
    if mode == 'Addition':
        a = rng.randint(1, max(1, limit - 1))
        b = rng.randint(1, max(1, limit - a))
        return {'a': a, 'b': b, 'ans': a + b, 'op': '+'}
    if mode == 'Subtraction':
        a = rng.randint(2, max(2, limit))
        b = rng.randint(1, a - 1 if a > 1 else 1)
        return {'a': a, 'b': b, 'ans': a - b, 'op': '−'}
    if mode == 'Compare':
        a = rng.randint(1, limit)
        b = rng.randint(1, limit)
        return {'a': a, 'b': b, 'ans': '>' if a > b else '<' if a < b else '=', 'op': 'compare'}
    if mode == 'Missing Numbers':
        a = rng.randint(1, max(1, limit - 1))
        b = rng.randint(1, max(1, limit - a))
        return {'a': a, 'b': b, 'ans': b, 'total': a + b, 'op': 'missing'}
    a = rng.randint(1, max(1, limit - 1))
    b = rng.randint(1, max(1, limit - a))
    return {'a': a, 'b': b, 'ans': a + b, 'op': 'bond'}


def make_page_items(mode, limit, count, rng):
    items = []
    seen_keys = set()
    for _ in range(count):
        chosen = None
        for _ in range(25):
            cand = _single_item(mode, limit, rng)
            key = (cand['a'], cand['b'], cand.get('total'))
            if key not in seen_keys:
                seen_keys.add(key)
                chosen = cand
                break
        if chosen is None:
            chosen = _single_item(mode, limit, rng)
        items.append(chosen)
    return items


def answer_string(it, mode):
    if mode == 'Counting':
        return str(it['a'])
    if mode == 'Compare':
        return it['ans']
    if mode == 'Missing Numbers':
        return str(it['b'])
    return str(it['ans'])


def draw_pic_row(c, asset, x, y, count, bw, icon=11, gap=2, max_w=90, font_pair=('Helvetica', 'Helvetica-Bold')):
    if count <= 0 or max_w <= 6:
        return
    shown = min(count, 8)
    step = min(icon + gap, max_w / max(1, shown))
    sz = max(7, min(icon, step - 1))
    for j in range(shown):
        fit_image(c, asset, x + j * step, y, sz, sz, bw, font_pair=font_pair)


def draw_domino_pips(c, x, y, w, h, n):
    c.setStrokeColor(INK)
    c.setLineWidth(1)
    c.roundRect(x, y, w, h, 4, fill=1, stroke=0)
    c.rect(x, y, w, h, fill=0, stroke=1)
    cols = min(5, max(1, n))
    rows = (n + cols - 1) // cols
    dot_r = min(2.4, (w - 8) / (cols * 3), (h - 8) / (rows * 3))
    c.setFillColor(INK)
    for k in range(n):
        rr = k // cols
        cc = k % cols
        cx = x + 6 + cc * ((w - 12) / max(1, cols)) + dot_r
        cy = y + h - 6 - rr * ((h - 12) / max(1, rows)) - dot_r
        c.circle(cx, cy, max(1.2, dot_r), fill=1, stroke=0)


def draw_activity(c, box, idx, it, mode, asset, bw, kind, font_pair, frame_style):
    x, y, w, h = box
    palette = [BLUE, GREEN, PINK, PURPLE, CREAM]
    rounded(c, x, y, w, h, white, HexColor('#C8D6DE'), 9, frame_style=frame_style)
    c.setFillColor(palette[(idx - 1) % len(palette)])
    c.circle(x + 15, y + h - 15, 9, fill=1, stroke=0)
    text(c, idx, x + 15, y + h - 18, 7, True, INK, 'center', font_pair=font_pair)

    if kind == 'graph' and idx == 1:
        text(c, 'Picture Graph — Count & Compare', x + 30, y + h - 19, 9, True, INK, font_pair=font_pair)
        bar_y = y + 18
        for row_i in range(3):
            ry = bar_y + row_i * 22
            fit_image(c, asset, x + 14, ry, 16, 16, bw, font_pair=font_pair)
            c.setStrokeColor(HexColor('#D7E1E7'))
            for cell in range(6):
                c.rect(x + 36 + cell * 22, ry, 20, 16, fill=0, stroke=1)
        return

    if mode == 'Counting':
        count = it['a']
        avail_w = max(24, w - 24)
        avail_h = max(20, h - 54)
        cols = min(5, max(1, int(avail_w // 26)))
        rows = (count + cols - 1) // cols
        icon = min(22, max(10, min(avail_w / max(1, cols) - 3, avail_h / max(1, rows) - 3)))
        for j in range(count):
            rr = j // cols
            cc = j % cols
            fit_image(c, asset, x + 12 + cc * (icon + 3), y + h - 32 - (rr + 1) * (icon + 3), icon, icon, bw, font_pair=font_pair)
        text(c, 'Count:', x + 12, y + 11, 8, True, MUTED, font_pair=font_pair)
        text(c, '______', x + w - 12, y + 11, 11, True, INK, 'right', font_pair=font_pair)
    else:
        top_y = y + h - 28
        pic_h = max(18, min(32, h * 0.28))
        pic_y = max(y + 30, top_y - pic_h)
        half_w = max(24, (w - 36) / 2)

        if mode in ('Addition', 'Subtraction', 'Compare'):
            fit_image(c, asset, x + 12, pic_y, half_w, pic_h, bw, font_pair=font_pair)
            fit_image(c, asset, x + 18 + half_w, pic_y, half_w, pic_h, bw, font_pair=font_pair)
            if h >= 115:
                draw_pic_row(c, asset, x + 12, pic_y - 13, it['a'], bw, icon=10, gap=1, max_w=half_w, font_pair=font_pair)
                draw_pic_row(c, asset, x + 18 + half_w, pic_y - 13, it['b'], bw, icon=10, gap=1, max_w=half_w, font_pair=font_pair)
        elif kind == 'domino':
            fit_image(c, asset, x + 12, pic_y, half_w, pic_h, bw, font_pair=font_pair)
            draw_domino_pips(c, x + 18 + half_w, pic_y, min(42, half_w), pic_h, min(it['a'], 10))
        else:
            fit_image(c, asset, x + 12, pic_y, half_w, pic_h, bw, font_pair=font_pair)

        if mode == 'Addition':
            expr = f"{it['a']} + {it['b']} = _____"
        elif mode == 'Subtraction':
            expr = f"{it['a']} − {it['b']} = _____"
        elif mode == 'Compare':
            expr = f"{it['a']}  _____  {it['b']}"
        elif mode == 'Missing Numbers':
            expr = f"{it['a']} + _____ = {it['total']}"
        else:
            expr = f"{it['a']} + {it['b']} = _____"

        fs = 14 if w > 180 else 11
        text(c, expr, x + w - 12, y + 11, fs, True, INK, 'right', font_pair=font_pair)


def template_boxes(kind, w, h):
    L, R = 36, w - 36
    B, T = 54, h - 125
    W = R - L
    H = T - B
    g = 10

    def grid(cols, rows):
        cw = (W - g * (cols - 1)) / cols
        ch = (H - g * (rows - 1)) / rows
        return [(L + j * (cw + g), B + (rows - 1 - i) * (ch + g), cw, ch) for i in range(rows) for j in range(cols)]

    if kind == 'grid':
        return grid(2, 3)
    if kind == 'train':
        ch = (H - 3 * g) / 4
        return [(L, B + i * (ch + g), W, ch) for i in range(4)]
    if kind in ('ten', 'quiz', 'bond', 'corners', 'sort', 'color'):
        return grid(2, 2)
    if kind == 'hunt':
        ch = (H - 3 * g) / 4
        return [(L, B + i * (ch + g), W, ch) for i in range(4)]
    if kind == 'path':
        return [
            (L, B + H * 0.70, W * 0.46, H * 0.27),
            (L + W * 0.54, B + H * 0.70, W * 0.46, H * 0.27),
            (L + W * 0.27, B + H * 0.36, W * 0.46, H * 0.27),
            (L, B, W * 0.46, H * 0.27),
            (L + W * 0.54, B, W * 0.46, H * 0.27),
        ]
    if kind == 'groups':
        return [
            (L, B + H * 0.53, W * 0.48, H * 0.42),
            (L + W * 0.52, B + H * 0.53, W * 0.48, H * 0.42),
            (L, B, W * 0.48, H * 0.48),
            (L + W * 0.52, B, W * 0.48, H * 0.48),
        ]
    if kind == 'ladder':
        return [(L + i * W * 0.055, B + i * H * 0.245, W * (0.72 + i * 0.07), H * 0.22) for i in range(4)]
    if kind in ('match', 'domino', 'review'):
        return grid(2, 3)
    if kind == 'missing':
        ch = (H - 4 * g) / 5
        return [(L, B + i * (ch + g), W, ch) for i in range(5)]
    if kind == 'spin':
        return [
            (L + W * 0.25, B + H * 0.53, W * 0.5, H * 0.43),
            (L, B, W * 0.48, H * 0.47),
            (L + W * 0.52, B, W * 0.48, H * 0.47),
        ]
    if kind == 'graph':
        return [
            (L, B + H * 0.48, W, H * 0.48),
            (L, B, W * 0.48, H * 0.44),
            (L + W * 0.52, B, W * 0.48, H * 0.44),
        ]
    if kind == 'detective':
        return [
            (L, B + H * 0.58, W, H * 0.36),
            (L, B + H * 0.30, W * 0.48, H * 0.24),
            (L + W * 0.52, B + H * 0.30, W * 0.48, H * 0.24),
            (L, B, W, H * 0.25),
        ]
    if kind == 'workspace':
        return [
            (L, B + H * 0.38, W, H * 0.60),
            (L, B, W * 0.48, H * 0.33),
            (L + W * 0.52, B, W * 0.48, H * 0.33),
        ]
    return grid(2, 3)


def make_pdf(page_specs, brand, title, mode, paper, bw, limit, font_pair, frame_style):
    size = A4 if paper == 'A4' else letter
    out = BytesIO()
    c = canvas.Canvas(out, pagesize=size)
    w, h = size
    answer_pages = []
    for pno, spec in enumerate(page_specs, 1):
        template = TEMPLATES[(pno - 1) % 20]
        name, _, kind = template
        draw_header(c, w, h, brand, title, mode, pno, len(page_specs), name, font_pair)
        boxes = template_boxes(kind, w, h)
        rng = random.Random(982451 + pno * 7919)
        page_items = make_page_items(mode, limit, len(boxes), rng)
        items = []
        for idx, (box, it) in enumerate(zip(boxes, page_items), 1):
            asset = spec['assets'][(idx - 1) % len(spec['assets'])]
            draw_activity(c, box, idx, it, mode, asset, bw, kind, font_pair, frame_style)
            items.append({'item': idx, 'answer': answer_string(it, mode), 'prompt': MODE_LABEL[mode]})
        answer_pages.append({'page': pno, 'template': name, 'items': items})
        c.showPage()
    c.save()
    return out.getvalue(), answer_pages


def make_answer_pdf(answer_pages, brand, title, paper, font_pair):
    size = A4 if paper == 'A4' else letter
    out = BytesIO()
    c = canvas.Canvas(out, pagesize=size)
    w, h = size
    for start in range(0, len(answer_pages), 2):
        c.setFillColor(PALE)
        c.rect(0, h - 100, w, 100, fill=1, stroke=0)
        text(c, brand, 40, h - 43, 10, True, MUTED, font_pair=font_pair)
        text(c, 'Answer Key', 40, h - 72, 20, True, INK, font_pair=font_pair)
        text(c, title[:70], w - 40, h - 52, 9, False, MUTED, 'right', font_pair=font_pair)
        y = h - 130
        for page in answer_pages[start:start + 2]:
            if y < 90:
                c.showPage()
                y = h - 60
            text(c, f"Page {page['page']} — {page['template']}", 42, y, 11, True, INK, font_pair=font_pair)
            y -= 20
            for item in page['items']:
                if y < 55:
                    c.showPage()
                    y = h - 60
                text(c, f"{item['item']}. {item['answer']}", 58, y, 9, False, INK, font_pair=font_pair)
                y -= 14
            y -= 15
        c.showPage()
    c.save()
    return out.getvalue()


def cover_png(brand, title, pages, mode):
    im = Image.new('RGB', (1800, 1800), '#F3F7FA')
    d = ImageDraw.Draw(im)
    try:
        f1 = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 74)
        f2 = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 42)
    except Exception:
        f1 = ImageFont.load_default()
        f2 = ImageFont.load_default()
    d.rounded_rectangle((55, 55, 1745, 1745), radius=70, fill='white', outline='#243746', width=10)
    d.rounded_rectangle((110, 110, 1690, 510), radius=55, fill='#FFF0C9')
    for txt, y, font in [(brand[:40], 195, f2), (title[:46], 300, f1)]:
        bb = d.textbbox((0, 0), txt, font=font)
        d.text(((1800 - (bb[2] - bb[0])) / 2, y), txt, font=font, fill='#243746')
    d.text((310, 660), mode.upper() + ' • PRINTABLE ACTIVITIES', font=f2, fill='#243746')
    d.rounded_rectangle((280, 900, 1520, 1210), radius=45, fill='#DCEEF7', outline='#243746', width=5)
    txt = f'{pages} PRINTABLE PAGES'
    bb = d.textbbox((0, 0), txt, font=f1)
    d.text(((1800 - (bb[2] - bb[0])) / 2, 1000), txt, font=f1, fill='#243746')
    d.text((410, 1450), 'NO PREP  •  PRINT & GO', font=f2, fill='#243746')
    b = BytesIO()
    im.save(b, format='PNG')
    return b.getvalue()


def listing_copy(title, mode, pages):
    return (
        f"TITLE\n{title} | Kindergarten {mode} Worksheets | No Prep Math Activities\n\n"
        f"DESCRIPTION\nMake math practice engaging with this printable kindergarten resource. "
        f"This set includes {pages} worksheet pages focused on {mode.lower()}. "
        f"Designed for classroom practice, centers, review, homework, or independent work.\n\n"
        f"WHAT'S INCLUDED\n- {pages} printable worksheet pages\n- Answer key PDF\n- Print-ready PDF files\n\n"
        f"SKILLS\n- Number sense and early math practice\n- Visual problem solving\n- Independent practice\n\n"
        f"PLEASE NOTE\nReview every page, answer, image license, and grade-level fit before publishing. "
        f"This listing text is a draft; verify marketplace policies and your rights to all uploaded artwork."
    )


@st.cache_data(show_spinner=False)
def get_pdf_page_count(pdf_bytes: bytes) -> int:
    doc = fitz.open(stream=pdf_bytes, filetype='pdf')
    count = len(doc)
    doc.close()
    return count


@st.cache_data(show_spinner=False)
def render_single_pdf_page(pdf_bytes: bytes, page_index: int, scale: float = 1.5) -> bytes:
    doc = fitz.open(stream=pdf_bytes, filetype='pdf')
    page = doc[page_index]
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    png_bytes = pix.tobytes('png')
    doc.close()
    return png_bytes


def show_real_worksheet_preview(pdf_bytes: bytes, key_prefix: str = 'worksheet'):
    total_pages = get_pdf_page_count(pdf_bytes)
    if total_pages <= 0:
        st.error('ไม่สามารถสร้างภาพตัวอย่างจากไฟล์ใบงานได้')
        return
    st.success(f'สร้างใบงานจริงแล้ว {total_pages} หน้า — ภาพด้านล่างมาจาก PDF ชุดเดียวกับที่จะดาวน์โหลด')
    selected = st.selectbox(
        'เลือกหน้าที่ต้องการตรวจสอบ',
        options=list(range(1, total_pages + 1)),
        format_func=lambda n: f'หน้า {n} จาก {total_pages}',
        key=f'{key_prefix}_page_selector',
    )
    main_png = render_single_pdf_page(pdf_bytes, selected - 1, scale=1.5)
    st.image(main_png, caption=f'Worksheet page {selected}', use_container_width=True)

    with st.expander(f'ดูภาพย่อทุกหน้า ({total_pages} หน้า)', expanded=False):
        cols = st.columns(3)
        for i in range(total_pages):
            thumb_png = render_single_pdf_page(pdf_bytes, i, scale=0.65)
            with cols[i % 3]:
                st.image(thumb_png, caption=f'หน้า {i + 1}', use_container_width=True)


st.markdown(
    """<style>
.block-container{padding-top:1.4rem;padding-bottom:2rem;max-width:1200px}
[data-testid="stSidebar"]{background:#f4f8fb}
.hero{padding:1.25rem 1.5rem;border-radius:20px;background:linear-gradient(120deg,#e5f3fb,#fff2d6);border:1px solid #d8e6ed;margin-bottom:1rem}
.hero h1{margin:0;color:#243746;font-size:2rem}.hero p{margin:.35rem 0 0;color:#617786}
div.stButton>button[kind="primary"]{border-radius:12px;font-weight:700;min-height:3rem}
</style>
<div class="hero"><h1>🐾 Happy Paws Factory</h1><p>ULTIMATE PRO • Printable worksheet studio for Teachers Pay Teachers</p></div>""",
    unsafe_allow_html=True,
)

font_options = get_font_options()

with st.sidebar:
    st.header('⚙️ Project settings')
    brand = st.text_input('Store / brand name', 'Happy Paws Learning')
    subject = st.selectbox('Product type', ['Math Worksheets', 'Math Detectives'])
    title = st.text_input(
        'Product title',
        'Kindergarten Math Worksheets' if subject == 'Math Worksheets' else 'Math Detectives — Read the Clues',
    )
    if subject == 'Math Worksheets':
        mode = st.selectbox(
            'Worksheet skill',
            MODES,
            format_func=lambda m: {
                'Counting': 'Counting',
                'Addition': 'Addition',
                'Subtraction': 'Subtraction',
                'Compare': 'Compare numbers',
                'Missing Numbers': 'Missing numbers',
                'Number Bonds': 'Number bonds',
            }[m],
        )
    else:
        mode = 'Counting'
    pages = st.number_input('Number of pages', min_value=1, max_value=200, value=20, step=1)
    limit = st.slider('Number range / difficulty', min_value=5, max_value=20, value=10)
    paper = st.selectbox('Paper size', ['US Letter', 'A4'])
    bw = st.radio('Artwork style', ['Black & white', 'Color']) == 'Black & white'
    font_choice = st.selectbox('Worksheet font', list(font_options.keys()))
    frame_choice = st.selectbox('Worksheet border / frame', FRAME_OPTIONS)
    font_pair = font_options[font_choice]
    frame_style = frame_choice

st.subheader('1. Image library')
cat = st.selectbox('Choose image category', ['Animals', 'Fruits', 'Vehicles', 'Objects', 'Mixed'])
uploads = st.file_uploader(
    'Upload extra PNG / JPG / WEBP images (optional)',
    type=['png', 'jpg', 'jpeg', 'webp'],
    accept_multiple_files=True,
)
uploaded = read_images(uploads)
assets, local_assets = combine_assets(uploaded, cat)
col1, col2, col3 = st.columns(3)
col1.metric('Images available', len(assets))
col2.metric('From asset folders', len(local_assets))
col3.metric('Uploaded this session', len(uploaded))

if assets:
    st.success('Image library ready. Images from your existing assets folders are loaded automatically.')
    with st.expander('Preview image library', expanded=False):
        cols = st.columns(min(6, len(assets)))
        for i, a in enumerate(assets[:60]):
            with cols[i % 6]:
                st.image(a['image'], caption=a['name'], use_container_width=True)
else:
    st.warning(
        'ยังไม่พบภาพใน assets/'
        + cat.lower()
        + ' และยังไม่มีภาพอัปโหลด กรุณาเพิ่มภาพในโฟลเดอร์ assets หรืออัปโหลดภาพด้านบน'
    )

st.subheader('2. Production settings')
image_mode = st.radio(
    'Image assignment',
    ['Automatic rotation', 'Assign images by page'],
    horizontal=True,
    disabled=(subject == 'Math Detectives'),
)
manual = {}
if assets and image_mode == 'Assign images by page' and subject == 'Math Worksheets':
    for start_page in range(1, int(pages) + 1, 10):
        with st.expander(f'Pages {start_page}–{min(start_page + 9, int(pages))}', expanded=(start_page == 1)):
            cols = st.columns(2)
            for j, pno in enumerate(range(start_page, min(start_page + 10, int(pages) + 1))):
                with cols[j % 2]:
                    manual[pno] = st.selectbox(
                        f'Page {pno}',
                        range(len(assets)),
                        format_func=lambda i: assets[i]['name'],
                        key=f'imgpage_{pno}',
                    )

if subject == 'Math Detectives':
    st.info('แต่ละหน้า มี 4 คดี แต่ละคดีมีคำใบ้ 3 ข้อที่เชื่อมโยงกัน เด็กต้องหาจำนวนผลไม้แต่ละชนิดและหาผลรวม โดยเฉลยคำนวณจากคำใบ้จริง')
else:
    st.info('มี 20 โครงสร้างหน้าแตกต่างกันตามลำดับหน้า พร้อมโจทย์ที่สุ่มแยกต่อหน้า')

st.subheader('3. Preview & production')
if subject == 'Math Worksheets':
    st.caption('Worksheet PDF + Answer Key + TPT cover PNG + listing draft + production report')
else:
    st.caption('Math Detectives PDF + calculated answer key + TPT cover PNG + listing draft + production report')

if st.button('🔍 Create 1-page production preview', use_container_width=True, disabled=(subject == 'Math Worksheets' and not assets)):
    if subject == 'Math Detectives':
        pdf, ap = make_detective_pdf(1, brand, title, paper, bw, int(limit), font_pair, frame_style)
        ans = make_detective_answer_pdf(ap, brand, title, paper, font_pair)
    else:
        specs = [{'assets': assets[:min(4, len(assets))]}]
        pdf, ap = make_pdf(specs, brand, title, mode, paper, bw, int(limit), font_pair, frame_style)
        ans = make_answer_pdf(ap, brand, title, paper, font_pair)
    st.session_state['preview_pdf'] = pdf
    st.session_state['preview_answer'] = ans

if 'preview_pdf' in st.session_state:
    st.subheader('ภาพตัวอย่างจากใบงานที่ผลิตจริง')
    show_real_worksheet_preview(st.session_state['preview_pdf'], 'single_preview')
    c1, c2 = st.columns(2)
    c1.download_button('⬇️ Download preview PDF', st.session_state['preview_pdf'], 'HPF_Preview.pdf', 'application/pdf', use_container_width=True)
    c2.download_button('⬇️ Download preview answer key', st.session_state['preview_answer'], 'HPF_Preview_Answer_Key.pdf', 'application/pdf', use_container_width=True)

generate_disabled = subject == 'Math Worksheets' and not assets
if st.button('🚀 Generate complete TPT product pack', type='primary', use_container_width=True, disabled=generate_disabled):
    with st.spinner('Building your complete product pack...'):
        if subject == 'Math Detectives':
            pdf, ap = make_detective_pdf(int(pages), brand, title, paper, bw, int(limit), font_pair, frame_style)
            ans = make_detective_answer_pdf(ap, brand, title, paper, font_pair)
        else:
            specs = []
            for pno in range(1, int(pages) + 1):
                if image_mode == 'Assign images by page':
                    chosen = [assets[manual.get(pno, 0)]]
                else:
                    offset = (pno - 1) % len(assets)
                    chosen = [assets[(offset + j) % len(assets)] for j in range(min(4, len(assets)))]
                specs.append({'assets': chosen})
            pdf, ap = make_pdf(specs, brand, title, mode, paper, bw, int(limit), font_pair, frame_style)
            ans = make_answer_pdf(ap, brand, title, paper, font_pair)
        cover = cover_png(brand, title, int(pages), subject if subject == 'Math Detectives' else mode)
        listing = listing_copy(title, subject if subject == 'Math Detectives' else mode, int(pages))
        pkg = BytesIO()
        with zipfile.ZipFile(pkg, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('01_Worksheets.pdf', pdf)
            z.writestr('02_Answer_Key.pdf', ans)
            z.writestr('03_TPT_Cover.png', cover)
            z.writestr('04_TPT_Listing_Draft.txt', listing)
            report = {
                'product_type': subject,
                'pages': int(pages),
                'mode': mode,
                'paper': paper,
                'number_range': int(limit),
                'font': font_choice,
                'frame': frame_choice,
                'answer_pages': ap,
                'layout_sequence': (
                    [TEMPLATES[i % 20][0] for i in range(int(pages))]
                    if subject == 'Math Worksheets'
                    else ['4 clue cases per page'] * int(pages)
                ),
                'images_used': [a.get('source', a['name']) for a in assets],
                'preview_source': 'Rendered PNG pages from the exact generated PDF',
                'font_applied_to_pdf': font_choice,
                'frame_applied_to_pdf': frame_choice,
            }
            z.writestr('05_Production_Report.json', json.dumps(report, indent=2, ensure_ascii=False))
            z.writestr(
                '06_REVIEW_BEFORE_SELLING.txt',
                'QUALITY CHECKLIST\n'
                '1. Confirm every question is appropriate for the selected grade and number range.\n'
                '2. Check that each answer key entry matches its worksheet item.\n'
                '3. Check visual clarity, writing space, image relevance, and print contrast.\n'
                '4. Print-test at actual size (US Letter or A4).\n'
                '5. Check image ownership/licensing and marketplace policies.\n'
                'IMPORTANT: This generator currently creates structured practice pages; teacher review is required before commercial publication. '
                'Do not describe the pack as standards-aligned to a named curriculum unless you have mapped and verified the learning objectives.',
            )
        st.session_state['final_zip'] = pkg.getvalue()
        st.session_state['final_pdf'] = pdf
        st.session_state['final_ans'] = ans
        st.session_state['final_cover'] = cover
        st.session_state['final_listing'] = listing
    st.success(f'สร้างชุดงาน {int(pages)} หน้า พร้อมเฉลย ปก และคำอธิบายสินค้าเรียบร้อย')

if 'final_zip' in st.session_state:
    st.subheader('ภาพใบงานที่ผลิตเสร็จแล้ว')
    st.caption('ภาพทุกหน้าแปลงมาจาก PDF ผลิตจริงชุดเดียวกับไฟล์ดาวน์โหลด')
    show_real_worksheet_preview(st.session_state['final_pdf'], 'final_product')
    st.download_button(
        '📦 Download complete TPT pack (ZIP)',
        st.session_state['final_zip'],
        'Happy_Paws_Factory_Ultimate_Pro_Pack.zip',
        'application/zip',
        type='primary',
        use_container_width=True,
    )
    with st.expander('Download individual files'):
        st.download_button('Worksheets PDF', st.session_state['final_pdf'], 'Worksheets.pdf', 'application/pdf')
        st.download_button('Answer Key PDF', st.session_state['final_ans'], 'Answer_Key.pdf', 'application/pdf')
        st.download_button('TPT Cover PNG', st.session_state['final_cover'], 'TPT_Cover.png', 'image/png')
        st.download_button('Listing Draft TXT', st.session_state['final_listing'], 'TPT_Listing_Draft.txt', 'text/plain')

with st.expander('📌 Notes & troubleshooting'):
    st.markdown(
        """- ระบบค้นหารูปภาพแบบ recursive จาก `assets/animals`, `assets/fruits`, `assets/vehicles`, `assets/objects`, `assets/images` รวมถึงโฟลเดอร์ย่อย
- ถ้าใช้ Streamlit Community Cloud ต้อง commit โฟลเดอร์ assets เข้า GitHub repository เดียวกับ app.py
- ไฟล์ภาพที่อัปโหลดผ่านหน้าเว็บจะอยู่เฉพาะ session ปัจจุบัน ส่วนภาพใน GitHub assets จะอ่านได้ทุกครั้ง
- Math Detectives สร้างคำใบ้จากค่าคำตอบชุดเดียวกันและคำนวณเฉลยตามความสัมพันธ์จริง
- ตรวจสอบ PDF และสิทธิ์การใช้ภาพก่อนนำไปจำหน่ายบน TPT"""
    )
