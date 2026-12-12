"""Write voiceover scripts, titles, descriptions and tags.

Uses Google Gemini (free tier) when GEMINI_API_KEY is set; otherwise varied templates.
Every script is built from the product's own data, so each video says something different.
"""
import json
import random
import re
from datetime import datetime, timezone

import requests

from .util import env, money, short_name

SHORT_TITLE_PATTERNS = {
    "question": "Would you use this {name}? {price}",
    "price_hook": "This {name} costs just {price}",
    "problem": "{benefit_short} — {name}",
    "pov": "POV: you finally found the right {type_lc}",
    "list": "3 reasons people love this {name}",
    "test": "Is this {name} worth {price}?",
}

LONG_TITLE_PATTERNS = {
    "top_under": "Top {n} {category} Finds Under {max_price} ({month})",
    "best_of": "{n} Best {category} Picks Right Now ({month})",
    "worth_it": "{n} {category} Products That Are Actually Worth It",
}

HOOKS = [
    "Stop scrolling if you need a better {type_lc}.",
    "This {name} is quietly one of our best finds.",
    "Here's a {type_lc} that actually makes life easier.",
    "If you've been looking for a {type_lc}, watch this.",
    "This might be the {type_lc} upgrade you didn't know you needed.",
    "Under {price}, and here's why it's worth a look.",
]
CTAS = [
    "Tap the product link to see today's price.",
    "The link is in the description. Free tracked shipping.",
    "Check the link for the current price and free shipping.",
    "Want one? The link is right below this video.",
]


def _vars(p):
    benefit = p["bullets"][0] if p["bullets"] else f"A smart {p['type'].lower()} pick"
    return {
        "name": short_name(p["title"], 3),
        "price": money(p["price"]),
        "type_lc": p["type"].lower().replace("&", "and"),
        "benefit_short": benefit.split(":")[0][:40],
    }


def gemini(prompt, model):
    key = env("GEMINI_API_KEY")
    if not key:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.9, "responseMimeType": "application/json"},
    }
    try:
        r = requests.post(url, json=body, timeout=60)
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text)
    except Exception:
        return None


def short_script(p, cfg, pattern):
    v = _vars(p)
    ai = gemini(
        "You write voiceover for a 25-40 second YouTube Short that shows one real product from our store. "
        "Be specific and honest: only claim things in the product data. No fake reviews, no fake scarcity, "
        "no medical claims. Plain spoken English, short sentences, 70-95 words, first sentence is a hook, "
        "end with: the link is in the description. Return JSON {\"script\": str, \"title\": str (max 70 chars, "
        f"no hashtags, style: {pattern}), \"keywords\": [5 search phrases people type on YouTube]}}.\n\n"
        f"Product: {p['title']}\nType: {p['type']}\nPrice: {v['price']}\nFacts: {' | '.join(p['bullets'])}\n"
        f"Description: {p['description'][:900]}",
        cfg.get("gemini_model", "gemini-2.0-flash"),
    )
    if ai and ai.get("script") and ai.get("title"):
        return {"script": ai["script"].strip(), "title": ai["title"].strip()[:90], "keywords": ai.get("keywords") or []}

    hook = random.choice(HOOKS).format(**v)
    lines = [hook, f"It's the {short_name(p['title'], 8)}."]
    for b in p["bullets"][:3]:
        b = b.rstrip(".")
        lines.append(b[0].upper() + b[1:] + ".")
    if p.get("compare_at") and p["compare_at"] > p["price"]:
        lines.append(f"It's {v['price']} right now instead of {money(p['compare_at'])}.")
    else:
        lines.append(f"It's {v['price']}, with free tracked shipping.")
    lines.append(random.choice(CTAS))
    title = SHORT_TITLE_PATTERNS.get(pattern, SHORT_TITLE_PATTERNS["price_hook"]).format(**v)
    return {"script": " ".join(lines), "title": title[:90], "keywords": [p["type"], short_name(p["title"], 3)]}


def long_script(products, category, cfg, pattern):
    month = datetime.now(timezone.utc).strftime("%B %Y")
    n = len(products)
    max_price = money(max(p["price"] for p in products)).replace(".00", "")
    v = {"n": n, "category": category, "max_price": max_price, "month": month}
    title = LONG_TITLE_PATTERNS.get(pattern, LONG_TITLE_PATTERNS["top_under"]).format(**v)
    intro = (
        f"Here are {n} {category.lower()} products from our store that are worth your money right now. "
        "Every one ships free with tracking, and the links are in the description."
    )
    segments = []
    for i, p in enumerate(products, 1):
        rank = n - i + 1
        facts = " ".join(b.rstrip(".") + "." for b in p["bullets"][:3]) or f"A solid {p['type'].lower()} pick."
        seg = f"Number {rank}. The {short_name(p['title'], 8)}. {facts} It's {money(p['price'])}."
        ai = gemini(
            "Rewrite this as natural, honest voiceover for one product in a top list video, 45-70 words, "
            "only use the given facts, no fake reviews. Return JSON {\"text\": str}.\n" + seg,
            cfg.get("gemini_model", "gemini-2.0-flash"),
        )
        if ai and ai.get("text"):
            seg = f"Number {rank}. " + re.sub(r"^number\s+\w+\.?\s*", "", ai["text"].strip(), flags=re.I)
        segments.append(seg)
    outro = "That's the list. If one of these caught your eye, the links are below. Subscribe for more finds every week."
    return {"title": title[:95], "intro": intro, "segments": segments, "outro": outro}


def description(products, cfg, kind):
    lines = []
    if kind == "short":
        p = products[0]
        lines.append(f"{p['title']} — {money(p['price'])}")
        lines.append(f"Shop it here: {p['url']}?{cfg['utm']}&utm_content=short")
        lines.append("")
        for b in p["bullets"][:4]:
            lines.append(f"• {b}")
    else:
        lines.append("Products in this video:")
        for i, p in enumerate(products, 1):
            lines.append(f"{i}. {p['title']} — {money(p['price'])}: {p['url']}?{cfg['utm']}&utm_content=long")
    lines.append("")
    lines.append("✓ Free tracked shipping  ✓ 30-day money-back guarantee  ✓ Secure checkout")
    stores = sorted({(p["store_name"], p["domain"]) for p in products})
    for name, dom in stores:
        lines.append(f"{name}: {dom}")
    lines.append("")
    lines.append(cfg["disclosure"])
    return "\n".join(lines)[:4900]


def tags(products, extra=None):
    out = []
    for p in products:
        out += [p["type"], short_name(p["title"], 3)]
        out += [t for t in p["tags"][:3]]
    out += (extra or []) + ["shopping finds", "product review", "free shipping"]
    seen, res, total = set(), [], 0
    for t in out:
        t = re.sub(r"[<>\"]", "", str(t)).strip()
        if not t or t.lower() in seen or len(t) > 30:
            continue
        if total + len(t) + 2 > 450:
            break
        seen.add(t.lower())
        res.append(t)
        total += len(t) + 2
    return res
