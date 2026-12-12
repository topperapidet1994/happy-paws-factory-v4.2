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

st.set_page_config(page_title='Happy Paws Factory | Freeform Studio', page_icon='🐾', layout='wide')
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
MINT = HexColor('#E0F5F1')

FRAME_OPTIONS = ['Rounded pastel', 'Double line', 'Dotted classroom', 'Bold badge', 'Minimal clean', 'Mixed per card']

TEMPLATES = [
    ('Freeform Mix', 'Varied card sizes & styles', 'freeform'),
    ('Asymmetric Split', 'Wide & compact zones', 'split'),
    ('Staggered Tiles', 'Shifted rhythm blocks', 'stagger'),
    ('Duo & Trio', 'Mixed two/three-row blocks', 'duotrio'),
    ('Showcase + Mini', 'Hero zone + quick tasks', 'hero_mini'),
    ('Playful Grid', 'Loose grid with varied styles', 'play_grid'),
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


def fit_image(c, asset, x, y, w, h, bw=False, font_pair=('Helvetica', 'Helvetica-Bold'), stretch_jitter=0.0):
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
        aspect_mod = 1.0 + stretch_jitter
        scale = min(w / (iw * aspect_mod), h / ih)
        dw, dh = iw * scale * aspect_mod, ih * scale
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
    text(c, f'{MODE_LABEL[mode]}  •  {layout} (Freeform)', 42, h - 88, 8, False, MUTED, font_pair=font_pair)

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
            eff_frame = rng.choice(FRAME_OPTIONS[:-1]) if frame_style == 'Mixed per card' else frame_style
            rounded(c, 34, y, w - 68, card_h, white, HexColor('#BFCFD8'), rng.randint(6, 16), frame_style=eff_frame)
            c.setFillColor([BLUE, GREEN, PINK, PURPLE, CREAM, MINT][i % 6])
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


def draw_ten_frame(c, x, y, box_w, box_h, count, asset, bw, font_pair, rng):
    cols, rows = 5, 2
    gap = 2
    cw = max(8, (box_w - (cols - 1) * gap) / cols)
    ch = max(8, (box_h - (rows - 1) * gap) / rows)
    c.setStrokeColor(HexColor('#9FB3C0'))
    c.setLineWidth(0.8)
    for r in range(rows):
        for col in range(cols):
            idx = r * cols + col
            cx = x + col * (cw + gap)
            cy = y + (rows - 1 - r) * (ch + gap)
            c.rect(cx, cy, cw, ch, fill=0, stroke=1)
            if idx < count:
                if rng.random() < 0.75:
                    fit_image(c, asset, cx + 1, cy + 1, cw - 2, ch - 2, bw, font_pair=font_pair, stretch_jitter=rng.uniform(-0.12, 0.12))
                else:
                    c.setFillColor(INK)
                    c.circle(cx + cw / 2, cy + ch / 2, min(cw, ch) * 0.28, fill=1, stroke=0)


def draw_number_bond(c, x, y, box_w, box_h, it, mode, font_pair):
    r = max(9, min(15, box_w * 0.13, box_h * 0.18))
    top_x, top_y = x + box_w * 0.5, y + box_h - r - 4
    left_x, bot_y = x + box_w * 0.27, y + r + 18
    right_x = x + box_w * 0.73

    c.setStrokeColor(INK)
    c.setLineWidth(1.1)
    c.line(top_x, top_y - r, left_x, bot_y + r)
    c.line(top_x, top_y - r, right_x, bot_y + r)

    total_val = it.get('total', it['ans'])
    if mode == 'Missing Numbers':
        top_lbl = str(total_val)
        left_lbl = str(it['a'])
        right_lbl = '?'
    elif mode == 'Subtraction':
        top_lbl = str(it['a'])
        left_lbl = str(it['b'])
        right_lbl = '?'
    else:
        top_lbl = '?'
        left_lbl = str(it['a'])
        right_lbl = str(it['b'])

    for cx, cy, lbl in [(top_x, top_y, top_lbl), (left_x, bot_y, left_lbl), (right_x, bot_y, right_lbl)]:
        c.setFillColor(white)
        c.circle(cx, cy, r, fill=1, stroke=1)
        text(c, lbl, cx, cy - 3.5, max(8, r * 0.8), True, INK, 'center', font_pair=font_pair)


def draw_freeform_activity(c, box, idx, it, mode, assets, bw, font_pair, frame_style, rng):
    x, y, w, h = box
    palette = [BLUE, GREEN, PINK, PURPLE, CREAM, MINT]
    eff_frame = rng.choice(FRAME_OPTIONS[:-1]) if frame_style == 'Mixed per card' else frame_style
    corner_r = rng.randint(5, 16)
    rounded(c, x, y, w, h, white, HexColor('#C8D6DE'), corner_r, frame_style=eff_frame)

    badge_x = x + rng.randint(12, 22)
    badge_y = y + h - rng.randint(13, 18)
    c.setFillColor(rng.choice(palette))
    c.circle(badge_x, badge_y, 9, fill=1, stroke=0)
    text(c, idx, badge_x, badge_y - 3, 7, True, INK, 'center', font_pair=font_pair)

    asset_main = rng.choice(assets)
    asset_alt = rng.choice(assets)
    style_pick = rng.choice(['scatter_pic', 'ten_frame', 'bond_visual', 'dual_compare', 'big_hero'])

    ans_y = y + rng.randint(9, 15)
    ans_fs = rng.randint(12, 17) if w > 175 else rng.randint(10, 14)

    if mode == 'Counting':
        count = it['a']
        if style_pick == 'ten_frame' and w >= 120 and h >= 85:
            draw_ten_frame(c, x + 12, y + 26, min(w - 24, 140), min(h - 46, 56), count, asset_main, bw, font_pair, rng)
        else:
            avail_w = max(24, w - 26)
            avail_h = max(22, h - 54)
            cols = min(5, max(1, int(avail_w // rng.randint(22, 30))))
            rows = (count + cols - 1) // cols
            base_icon = min(28, max(10, min(avail_w / max(1, cols) - 3, avail_h / max(1, rows) - 3)))
            for j in range(count):
                rr = j // cols
                cc = j % cols
                scale_j = rng.uniform(0.75, 1.15)
                sz = max(9, base_icon * scale_j)
                jx = rng.uniform(-2, 2)
                jy = rng.uniform(-2, 2)
                px = x + 12 + cc * (base_icon + 4) + jx
                py = y + h - 30 - (rr + 1) * (base_icon + 4) + jy
                fit_image(c, asset_main, px, py, sz, sz, bw, font_pair=font_pair, stretch_jitter=rng.uniform(-0.15, 0.15))

        prompt_style = rng.choice(['Count:', 'How many?', 'Total:'])
        text(c, prompt_style, x + 12, ans_y, 8, True, MUTED, font_pair=font_pair)
        blank_len = rng.choice(['_____', '______', '____'])
        text(c, blank_len, x + w - 12, ans_y, ans_fs, True, INK, 'right', font_pair=font_pair)
    else:
        top_zone_y = y + h - 28
        avail_h = max(22, top_zone_y - (y + 30))
        pic_h = min(avail_h, rng.uniform(22, 44))
        pic_y = max(y + 28, top_zone_y - pic_h)

        if style_pick == 'bond_visual' and w >= 130 and h >= 95:
            draw_number_bond(c, x + 10, y + 22, min(w * 0.45, 135), min(h - 36, 76), it, mode, font_pair)
        elif mode in ('Addition', 'Subtraction', 'Compare'):
            half_w = max(24, (w - 38) / 2)
            w1 = half_w * rng.uniform(0.75, 1.12)
            w2 = half_w * rng.uniform(0.75, 1.12)
            fit_image(c, asset_main, x + 12, pic_y, w1, pic_h, bw, font_pair=font_pair, stretch_jitter=rng.uniform(-0.14, 0.14))
            fit_image(c, asset_alt, x + 18 + half_w, pic_y, w2, pic_h, bw, font_pair=font_pair, stretch_jitter=rng.uniform(-0.14, 0.14))
            if h >= 115 and rng.random() < 0.7:
                mini_sz = rng.uniform(8, 12)
                for k in range(min(it['a'], 7)):
                    fit_image(c, asset_main, x + 12 + k * (mini_sz + 1), pic_y - mini_sz - 2, mini_sz, mini_sz, bw, font_pair=font_pair)
                for k in range(min(it['b'], 7)):
                    fit_image(c, asset_alt, x + 18 + half_w + k * (mini_sz + 1), pic_y - mini_sz - 2, mini_sz, mini_sz, bw, font_pair=font_pair)
        else:
            hero_w = min(w * rng.uniform(0.28, 0.48), 75)
            fit_image(c, asset_main, x + 14, pic_y, hero_w, pic_h, bw, font_pair=font_pair, stretch_jitter=rng.uniform(-0.15, 0.15))

        blank = rng.choice(['____', '_____', '______'])
        if mode == 'Addition':
            expr = f"{it['a']} + {it['b']} = {blank}"
        elif mode == 'Subtraction':
            expr = f"{it['a']} − {it['b']} = {blank}"
        elif mode == 'Compare':
            expr = f"{it['a']}  {blank}  {it['b']}"
        elif mode == 'Missing Numbers':
            expr = f"{it['a']} + {blank} = {it['total']}"
        else:
            expr = f"{it['a']} + {it['b']} = {blank}"

        align_expr = rng.choice(['right', 'left']) if w > 220 else 'right'
        if align_expr == 'left' and style_pick != 'bond_visual':
            text(c, expr, x + 12, ans_y, ans_fs, True, INK, 'left', font_pair=font_pair)
        else:
            text(c, expr, x + w - 12, ans_y, ans_fs, True, INK, 'right', font_pair=font_pair)


def freeform_boxes(kind, w, h, rng):
    L, R = 34, w - 34
    B, T = 52, h - 122
    W = R - L
    H = T - B
    g = rng.randint(8, 14)

    pattern = kind
    if kind == 'freeform':
        pattern = rng.choice(['split', 'stagger', 'duotrio', 'hero_mini', 'play_grid'])

    if pattern == 'split':
        top_h = H * rng.uniform(0.26, 0.36)
        mid_h = H * rng.uniform(0.28, 0.36)
        bot_h = max(60, H - top_h - mid_h - 2 * g)
        y3 = B + bot_h + g
        y2 = y3 + mid_h + g
        return [
            (L, y2, W * 0.58, top_h),
            (L + W * 0.58 + g, y2, W * 0.42 - g, top_h),
            (L, y3, W * 0.42, mid_h),
            (L + W * 0.42 + g, y3, W * 0.58 - g, mid_h),
            (L, B, W * 0.5, bot_h),
            (L + W * 0.5 + g, B, W * 0.5 - g, bot_h),
        ]

    if pattern == 'stagger':
        rows = 4
        ch = (H - (rows - 1) * g) / rows
        out = []
        for i in range(rows):
            yy = B + (rows - 1 - i) * (ch + g)
            shift = rng.uniform(0, W * 0.08)
            left_w = W * rng.uniform(0.42, 0.56) - shift * 0.5
            right_w = max(70, W - left_w - g)
            out.append((L + shift * 0.3, yy, left_w, ch))
            out.append((L + left_w + g, yy, right_w, ch))
        return out

    if pattern == 'duotrio':
        top_h = H * 0.34
        bot_h = max(65, H - top_h - g)
        y_bot = B
        y_top = B + bot_h + g
        w_top = (W - g) / 2
        w_bot = (W - 2 * g) / 3
        return [
            (L, y_top, w_top, top_h),
            (L + w_top + g, y_top, w_top, top_h),
            (L, y_bot, w_bot, bot_h),
            (L + w_bot + g, y_bot, w_bot, bot_h),
            (L + 2 * (w_bot + g), y_bot, w_bot, bot_h),
        ]

    if pattern == 'hero_mini':
        hero_h = H * 0.42
        sub_h = max(65, H - hero_h - g)
        y_sub = B
        y_hero = B + sub_h + g
        w2 = (W - g) / 2
        half_sub = (sub_h - g) / 2
        return [
            (L, y_hero, W, hero_h),
            (L, y_sub + half_sub + g, w2, half_sub),
            (L + w2 + g, y_sub + half_sub + g, w2, half_sub),
            (L, y_sub, w2, half_sub),
            (L + w2 + g, y_sub, w2, half_sub),
        ]

    cols = rng.choice([2, 3])
    rows = rng.choice([2, 3])
    cw = (W - (cols - 1) * g) / cols
    ch = (H - (rows - 1) * g) / rows
    out = []
    for r_i in range(rows):
        for c_i in range(cols):
            bx = L + c_i * (cw + g) + rng.uniform(-2, 2)
            by = B + (rows - 1 - r_i) * (ch + g) + rng.uniform(-2, 2)
            bw_box = max(65, cw * rng.uniform(0.92, 1.0))
            bh_box = max(55, ch * rng.uniform(0.92, 1.0))
            out.append((bx, by, bw_box, bh_box))
    return out


def make_pdf(page_specs, brand, title, mode, paper, bw, limit, font_pair, frame_style):
    size = A4 if paper == 'A4' else letter
    out = BytesIO()
    c = canvas.Canvas(out, pagesize=size)
    w, h = size
    answer_pages = []
    for pno, spec in enumerate(page_specs, 1):
        rng = random.Random(982451 + pno * 7919)
        template = TEMPLATES[(pno - 1) % len(TEMPLATES)]
        name, _, kind = template
        draw_header(c, w, h, brand, title, mode, pno, len(page_specs), name, font_pair)
        boxes = freeform_boxes(kind, w, h, rng)
        page_items = make_page_items(mode, limit, len(boxes), rng)
        items = []
        for idx, (box, it) in enumerate(zip(boxes, page_items), 1):
            draw_freeform_activity(c, box, idx, it, mode, spec['assets'], bw, font_pair, frame_style, rng)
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
<div class="hero"><h1>🐾 Happy Paws Factory</h1><p>FREEFORM STUDIO • Unfixed image sizes & randomized question styles</p></div>""",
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
    st.info('โหมดออกแบบอิสระ: สุ่มจัดสัดส่วนกล่อง ขนาดภาพ สัดส่วนรูป และรูปแบบโจทย์ (ภาพกระจัดกระจาย, Ten-Frame, Number Bond, สมการ) แตกต่างกันในแต่ละข้อ')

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
        specs = [{'assets': assets}]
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
                    chosen = [assets[(offset + j) % len(assets)] for j in range(len(assets))]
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
                'layout_mode': 'Freeform randomized layout & question style',
                'answer_pages': ap,
                'layout_sequence': (
                    [TEMPLATES[i % len(TEMPLATES)][0] for i in range(int(pages))]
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
