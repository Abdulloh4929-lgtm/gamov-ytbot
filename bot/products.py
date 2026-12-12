"""Fetch sellable products from the stores' public /products.json feeds."""
import random
import re

import requests

from .util import clean_title, strip_html

HEADERS = {"User-Agent": "Mozilla/5.0 (ytbot; +https://github.com)"}


def fetch_store(store, max_pages=12):
    products = []
    for page in range(1, max_pages + 1):
        url = f"{store['domain'].rstrip('/')}/products.json?limit=250&page={page}"
        r = requests.get(url, headers=HEADERS, timeout=30)
        if r.status_code != 200:
            break
        batch = r.json().get("products", [])
        if not batch:
            break
        for p in batch:
            p["_store"] = store
        products.extend(batch)
        if len(batch) < 250:
            break
    return products


def _bad(p, cfg):
    t = (p.get("title") or "").lower()
    if p.get("product_type") in cfg.get("exclude_product_types", []):
        return True
    return any(w in t for w in cfg.get("exclude_title_words", []))


def normalize(p):
    variants = p.get("variants") or []
    available = [v for v in variants if v.get("available")]
    if not available:
        return None
    v = min(available, key=lambda x: float(x.get("price") or 0))
    images = [img["src"] for img in (p.get("images") or []) if img.get("src")]
    if not images:
        return None
    desc = strip_html(p.get("body_html"))
    bullets = extract_bullets(desc)
    store = p["_store"]
    compare = v.get("compare_at_price")
    return {
        "uid": f"{store['key']}:{p['id']}",
        "id": p["id"],
        "store_key": store["key"],
        "store_name": store["name"],
        "accent": store.get("accent", "#3B82F6"),
        "domain": store["domain"],
        "handle": p["handle"],
        "url": f"{store['domain'].rstrip('/')}/products/{p['handle']}",
        "title": clean_title(p.get("title")),
        "raw_title": p.get("title") or "",
        "type": p.get("product_type") or "Everything Else",
        "vendor": p.get("vendor") or "",
        "tags": p.get("tags") if isinstance(p.get("tags"), list) else [t.strip() for t in (p.get("tags") or "").split(",") if t.strip()],
        "price": float(v.get("price") or 0),
        "compare_at": float(compare) if compare else None,
        "images": images,
        "description": desc[:3000],
        "bullets": bullets,
    }


def extract_bullets(desc, n=4):
    lines = [l.strip(" •-*•\t") for l in desc.split("\n")]
    lines = [l for l in lines if 18 <= len(l) <= 140 and not re.match(r"^(features?|specifications?|package|includes?|note)\b", l, re.I)]
    if len(lines) < 2:
        sentences = re.split(r"(?<=[.!?])\s+", desc)
        lines = [s.strip() for s in sentences if 25 <= len(s.strip()) <= 140]
    out = []
    for l in lines:
        if ":" in l and len(l.split(":")[0]) < 30:
            k, val = l.split(":", 1)
            l = f"{k.strip()}: {val.strip()}"
        if l not in out:
            out.append(l.rstrip("."))
        if len(out) >= n:
            break
    return out


def load_catalog(cfg):
    items = []
    errors = []
    for store in cfg["stores"]:
        try:
            raw = fetch_store(store)
        except Exception as e:  # network or store errors are reported, not fatal
            errors.append(f"{store['name']}: {e}")
            continue
        for p in raw:
            if _bad(p, cfg):
                continue
            n = normalize(p)
            if n and n["price"] >= cfg.get("min_price", 0):
                items.append(n)
    random.shuffle(items)
    return items, errors
