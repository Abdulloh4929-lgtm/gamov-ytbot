"""Compose video slides and thumbnails with Pillow from real product photos."""
import io
import textwrap

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .util import FONT_BODY, FONT_DISPLAY, money

INK = (11, 27, 51)
WHITE = (255, 255, 255)


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def font(size, display=False, weight="Bold"):
    if display:
        return ImageFont.truetype(FONT_DISPLAY, size)
    f = ImageFont.truetype(FONT_BODY, size)
    try:
        f.set_variation_by_name(weight)
    except Exception:
        pass
    return f


_cache = {}


def fetch_image(url):
    if url in _cache:
        return _cache[url].copy()
    if url.startswith(("/", "file:")):
        img = Image.open(url.replace("file://", ""))
    else:
        src = url if "width=" in url else (url + ("&" if "?" in url else "?") + "width=1400")
        r = requests.get(src, timeout=40, headers={"User-Agent": "Mozilla/5.0 (ytbot)"})
        r.raise_for_status()
        img = Image.open(io.BytesIO(r.content))
    img = ImageOps.exif_transpose(img).convert("RGBA")
    bg = Image.new("RGBA", img.size, WHITE + (255,))
    bg.alpha_composite(img)
    img = bg.convert("RGB")
    _cache[url] = img
    return img.copy()


def cover(img, w, h):
    return ImageOps.fit(img, (w, h), Image.LANCZOS, centering=(0.5, 0.5))


def contain(img, w, h):
    im = img.copy()
    im.thumbnail((w, h), Image.LANCZOS)
    return im


def rounded(im, radius):
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.size[0] - 1, im.size[1] - 1], radius, fill=255)
    out = Image.new("RGBA", im.size)
    out.paste(im, (0, 0), mask)
    return out


def card(img, w, h, radius=48, pad=40):
    c = Image.new("RGB", (w, h), WHITE)
    inner = contain(img, w - 2 * pad, h - 2 * pad)
    c.paste(inner, ((w - inner.width) // 2, (h - inner.height) // 2))
    return rounded(c, radius)


def shadow(size, radius, blur=40, alpha=110):
    w, h = size
    s = Image.new("RGBA", (w + blur * 4, h + blur * 4), (0, 0, 0, 0))
    ImageDraw.Draw(s).rounded_rectangle([blur * 2, blur * 2, blur * 2 + w, blur * 2 + h], radius, fill=(0, 0, 0, alpha))
    return s.filter(ImageFilter.GaussianBlur(blur)), blur * 2


def backdrop(img, w, h, accent):
    bg = cover(img, w, h).filter(ImageFilter.GaussianBlur(60)).convert("RGB")
    dark = Image.new("RGB", (w, h), INK)
    bg = Image.blend(bg, dark, 0.62)
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([-w * 0.2, h * 0.55, w * 1.2, h * 1.35], fill=hex_rgb(accent) + (70,))
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    out = bg.convert("RGBA")
    out.alpha_composite(glow)
    return out


def pill(draw, xy, text, f, fill, color, pad=(28, 14)):
    x, y = xy
    tw = draw.textlength(text, font=f)
    asc, desc = f.getmetrics()
    h = asc + desc
    draw.rounded_rectangle([x, y, x + tw + pad[0] * 2, y + h + pad[1] * 2], radius=(h + pad[1] * 2) // 2, fill=fill)
    draw.text((x + pad[0], y + pad[1]), text, font=f, fill=color)
    return tw + pad[0] * 2, h + pad[1] * 2


def short_slide(product, img_url, w=1080, h=1920):
    img = fetch_image(img_url)
    canvas = backdrop(img, w, h, product["accent"])
    d = ImageDraw.Draw(canvas)
    pill(d, (60, 90), product["store_name"].upper(), font(34, weight="Bold"), hex_rgb(product["accent"]), INK)
    cw, ch = w - 120, w - 120
    c = card(img, cw, ch, radius=56, pad=50)
    sh, off = shadow(c.size, 56)
    top = 250
    canvas.alpha_composite(sh, (60 - off, top - off + 24))
    canvas.alpha_composite(c, (60, top))
    price_txt = money(product["price"])
    pw, _ = pill(d, (60, top + ch + 36), price_txt, font(64, weight="Bold"), WHITE, INK, pad=(36, 16))
    if product.get("compare_at") and product["compare_at"] > product["price"]:
        f = font(40, weight="Medium")
        old = money(product["compare_at"])
        x = 60 + pw + 24
        y = top + ch + 62
        d.text((x, y), old, font=f, fill=(200, 210, 225))
        tw = d.textlength(old, font=f)
        d.line([x, y + 26, x + tw, y + 26], fill=(200, 210, 225), width=4)
    d.text((60, top + ch + 150), "Free tracked shipping · 30-day returns", font=font(36, weight="Medium"), fill=(220, 228, 240))
    return canvas.convert("RGB")


def long_slide(product, img_url, rank, total, w=1920, h=1080):
    img = fetch_image(img_url)
    canvas = backdrop(img, w, h, product["accent"])
    d = ImageDraw.Draw(canvas)
    size = 860
    c = card(img, size, size, radius=48, pad=44)
    sh, off = shadow(c.size, 48)
    x0, y0 = 90, (h - size) // 2
    canvas.alpha_composite(sh, (x0 - off, y0 - off + 20))
    canvas.alpha_composite(c, (x0, y0))
    tx = x0 + size + 90
    tw = w - tx - 90
    d.text((tx, 140), f"#{rank}", font=font(150, display=True), fill=hex_rgb(product["accent"]))
    title_f = font(58, weight="Bold")
    lines = wrap(d, product["title"], title_f, tw)[:3]
    y = 330
    for line in lines:
        d.text((tx, y), line, font=title_f, fill=WHITE)
        y += 72
    y += 20
    pill(d, (tx, y), money(product["price"]), font(54, weight="Bold"), WHITE, INK, pad=(32, 14))
    y += 120
    bf = font(36, weight="Regular")
    for b in product["bullets"][:3]:
        bl = wrap(d, b, bf, tw - 44)[:2]
        d.ellipse([tx, y + 16, tx + 14, y + 30], fill=hex_rgb(product["accent"]))
        for line in bl:
            d.text((tx + 40, y), line, font=bf, fill=(225, 232, 243))
            y += 48
        y += 16
    pill(d, (tx, 70), product["store_name"].upper(), font(28, weight="Bold"), hex_rgb(product["accent"]), INK, pad=(22, 10))
    return canvas.convert("RGB")


def title_card(text, sub, accent, w=1920, h=1080):
    canvas = Image.new("RGBA", (w, h), INK + (255,))
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([w * 0.1, h * 0.3, w * 0.9, h * 1.4], fill=hex_rgb(accent) + (90,))
    canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(160)))
    d = ImageDraw.Draw(canvas)
    f = font(120 if w > h else 110, display=True)
    lines = wrap(d, text.upper(), f, w - 240)[:3]
    total = len(lines) * 140
    y = (h - total) // 2 - 40
    for line in lines:
        tw = d.textlength(line, font=f)
        d.text(((w - tw) / 2, y), line, font=f, fill=WHITE)
        y += 140
    sf = font(44, weight="Medium")
    sw = d.textlength(sub, font=sf)
    d.text(((w - sw) / 2, y + 30), sub, font=sf, fill=(200, 212, 230))
    return canvas.convert("RGB")


def wrap(draw, text, f, max_w):
    words = text.split()
    lines, cur = [], ""
    for w_ in words:
        test = (cur + " " + w_).strip()
        if draw.textlength(test, font=f) <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w_
    if cur:
        lines.append(cur)
    return lines


def thumbnail(products, headline, accent, out_path, w=1280, h=720):
    img = fetch_image(products[0]["images"][0])
    canvas = backdrop(img, w, h, accent)
    d = ImageDraw.Draw(canvas)
    main = card(img, 540, 540, radius=40, pad=30)
    if len(products) > 1:
        try:
            second = card(fetch_image(products[1]["images"][0]), 250, 250, radius=30, pad=18)
            sh, off = shadow(second.size, 32, blur=24)
            canvas.alpha_composite(sh, (w - 700 - off, 430 - off + 12))
            canvas.alpha_composite(second, (w - 700, 430))
        except Exception:
            pass
    sh, off = shadow(main.size, 40, blur=30)
    canvas.alpha_composite(sh, (w - 590 - off, 90 - off + 16))
    canvas.alpha_composite(main, (w - 590, 90))
    f = font(112, display=True)
    lines = wrap(d, headline.upper(), f, int(w * 0.40))[:3]
    if len(lines) == 3:
        f = font(96, display=True)
        lines = wrap(d, headline.upper(), f, int(w * 0.40))[:3]
    y = h // 2 - len(lines) * 62
    for i, line in enumerate(lines):
        fill = hex_rgb(accent) if i == len(lines) - 1 else WHITE
        d.text((64, y), line, font=f, fill=fill, stroke_width=4, stroke_fill=INK)
        y += 124
    canvas.convert("RGB").save(out_path, "JPEG", quality=90)
    return out_path
