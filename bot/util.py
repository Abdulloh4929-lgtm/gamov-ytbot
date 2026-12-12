import json
import os
import re
import time
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = ROOT / "state"
OUT_DIR = ROOT / "out"
FONTS = ROOT / "assets" / "fonts"
FONT_DISPLAY = str(FONTS / "Anton-Regular.ttf")
FONT_BODY = str(FONTS / "DMSans.ttf")


def load_config():
    with open(ROOT / "config.json", encoding="utf-8") as f:
        return json.load(f)


def load_json(path, default):
    p = Path(path)
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def strip_html(html):
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html or "", flags=re.S | re.I)
    text = re.sub(r"<br\s*/?>|</p>|</li>|</h\d>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = unescape(text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def clean_title(title, max_len=60):
    t = re.sub(r"\s*\((refurbished|renewed)\)\s*", " (Refurbished) ", title or "", flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" -|,")
    if len(t) > max_len:
        cut = t[:max_len].rsplit(" ", 1)[0]
        t = cut.rstrip(" -|,:;")
    return t


STOP = {"with", "for", "and", "of", "the", "in", "to", "a", "an", "on", "by", "&", "+"}


def short_name(title, words=5):
    t = re.split(r"[,|\-–(]", clean_title(title, 80))[0].strip()
    parts = t.split()[:words]
    while len(parts) > 1 and parts[-1].lower() in STOP:
        parts.pop()
    return " ".join(parts) if parts else title


def money(value):
    v = float(value)
    return f"${v:,.0f}" if v == int(v) else f"${v:,.2f}"


def now_ts():
    return int(time.time())


def env(name, default=None):
    v = os.environ.get(name)
    return v if v not in (None, "") else default
