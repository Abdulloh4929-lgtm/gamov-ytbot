"""Learns from the channel's own analytics and decides what to post next.

- Picks product categories and stores with an explore/exploit rule (more of what works,
  but always some new tests).
- Picks title patterns the same way.
- Tunes Shorts length from average view percentage.
- Flags problems (videos locked private, rejected uploads, zero-view streaks).
"""
import math
import random
import time
from collections import defaultdict

from .script import LONG_TITLE_PATTERNS, SHORT_TITLE_PATTERNS
from .util import STATE_DIR, load_json, now_ts, save_json

STATE = STATE_DIR / "state.json"
INSIGHTS = STATE_DIR / "insights.json"


def load_state():
    return load_json(STATE, {"videos": [], "posted": {}, "errors": []})


def save_state(state):
    state["videos"] = state["videos"][-1500:]
    state["errors"] = state["errors"][-200:]
    save_json(STATE, state)


def load_insights():
    return load_json(INSIGHTS, {"category": {}, "store": {}, "pattern_short": {}, "pattern_long": {}, "short_seconds": 32, "updated": 0, "notes": []})


def _choice(scores, options, exploration):
    """scores: name -> avg views. Softmax over log views with epsilon exploration."""
    options = list(options)
    if not options:
        return None
    if random.random() < exploration or not any(o in scores for o in options):
        untested = [o for o in options if o not in scores]
        return random.choice(untested or options)
    weights = [math.exp(math.log1p(scores.get(o, {}).get("avg_views", 0)) / 1.5) for o in options]
    return random.choices(options, weights=weights, k=1)[0]


def pick_pattern(kind, insights, exploration):
    pats = SHORT_TITLE_PATTERNS if kind == "short" else LONG_TITLE_PATTERNS
    return _choice(insights.get(f"pattern_{kind}", {}), pats.keys(), exploration)


def pick_short_product(catalog, state, insights, cfg):
    cutoff = now_ts() - cfg.get("no_repeat_days", 45) * 86400
    recent = {uid for uid, ts in state["posted"].items() if ts > cutoff}
    last_cats = [v.get("category") for v in state["videos"][-2:]]
    pool = [p for p in catalog if p["uid"] not in recent and p["type"] not in last_cats] or [p for p in catalog if p["uid"] not in recent]
    if not pool:
        return None
    cats = defaultdict(list)
    for p in pool:
        cats[p["type"]].append(p)
    cat = _choice(insights.get("category", {}), cats.keys(), cfg.get("exploration", 0.3))
    choices = cats[cat]
    choices.sort(key=lambda p: (len(p["bullets"]), len(p["images"])), reverse=True)
    return random.choice(choices[: max(3, len(choices) // 3)])


def pick_long_group(catalog, state, insights, cfg):
    n = cfg["long"]["products_per_video"]
    cutoff = now_ts() - 20 * 86400
    recent_long = {uid for v in state["videos"] if v.get("kind") == "long" and v.get("ts", 0) > cutoff for uid in v.get("products", [])}
    by_cat = defaultdict(list)
    for p in catalog:
        if p["uid"] not in recent_long:
            by_cat[p["type"]].append(p)
    eligible = {c: ps for c, ps in by_cat.items() if len(ps) >= 5}
    if not eligible:
        # merge into broad groups when categories are small
        merged = defaultdict(list)
        for c, ps in by_cat.items():
            merged[broad(c)].extend(ps)
        eligible = {c: ps for c, ps in merged.items() if len(ps) >= 5}
    if not eligible:
        return None, None
    cat = _choice(insights.get("category", {}), eligible.keys(), cfg.get("exploration", 0.3))
    group = eligible[cat]
    random.shuffle(group)
    group = sorted(group[: n * 2], key=lambda p: p["price"])[:n]
    return cat, group


def broad(t):
    t = t.lower()
    for key, words in {
        "Home & Kitchen": ["kitchen", "home", "bed", "bath", "light", "decor", "furniture", "storage", "garden", "dining", "appliance", "blanket", "cooker"],
        "Tech & Gadgets": ["phone", "audio", "headphone", "speaker", "tablet", "laptop", "computer", "camera", "watch", "tv", "game", "smart"],
        "Fashion": ["women", "men", "shoe", "bag", "hat", "glove", "sock"],
        "Jewelry": ["earring", "necklace", "bracelet", "ring"],
        "Beauty & Health": ["beauty", "health", "massag", "fragrance", "groom"],
        "Toys & Kids": ["toy", "baby", "school", "gift"],
        "Sports & Outdoors": ["fitness", "outdoor", "sport"],
        "Car Accessories": ["auto", "jump"],
    }.items():
        if any(w in t for w in words):
            return key
    return "Trending"


def learn(state, analytics, statuses):
    """Aggregate performance by category, store and title pattern; tune Shorts length."""
    by_vid = {r["video"]: r for r in analytics}
    agg = {k: defaultdict(lambda: {"n": 0, "views": 0.0, "avp": 0.0}) for k in ("category", "store", "pattern_short", "pattern_long")}
    short_avp = []
    for v in state["videos"]:
        r = by_vid.get(v["id"])
        if not r or now_ts() - v.get("ts", 0) < 36 * 3600:
            continue
        views = float(r.get("views", 0))
        avp = float(r.get("averageViewPercentage", 0))
        keys = [("category", v.get("category")), ("store", v.get("store"))]
        keys.append((f"pattern_{v['kind']}", v.get("pattern")))
        for k, val in keys:
            if val:
                a = agg[k][val]
                a["n"] += 1
                a["views"] += views
                a["avp"] += avp
        if v["kind"] == "short":
            short_avp.append((v.get("seconds", 32), avp))
    ins = load_insights()
    for k, d in agg.items():
        ins[k] = {name: {"n": a["n"], "avg_views": round(a["views"] / a["n"], 1), "avg_view_pct": round(a["avp"] / a["n"], 1)} for name, a in d.items() if a["n"]}
    if len(short_avp) >= 6:
        recent = short_avp[-20:]
        avg = sum(a for _, a in recent) / len(recent)
        cur = ins.get("short_seconds", 32)
        if avg < 55:
            cur = max(20, cur - 3)
        elif avg > 85:
            cur = min(45, cur + 3)
        ins["short_seconds"] = cur
    notes = []
    locked = [vid for vid, s in statuses.items() if s.get("rejection") or s.get("upload_status") in ("rejected", "failed")]
    if locked:
        notes.append(f"{len(locked)} video(s) rejected or failed processing: {', '.join(locked[:5])}")
    priv = [vid for vid, s in statuses.items() if s.get("privacy") == "private"]
    if priv and len(priv) == len(statuses):
        notes.append("All uploads are private. If you did not choose this, the Google Cloud project is not yet verified: submit the YouTube API audit form so uploads can be public.")
    zero = [v for v in state["videos"][-10:] if statuses.get(v["id"], {}).get("views", 1) == 0 and now_ts() - v.get("ts", 0) > 48 * 3600]
    if len(zero) >= 5:
        notes.append("5+ recent videos have 0 views after 48h: check for a copyright claim, a restriction, or shadow-limits; slow down to 1-2 uploads/day.")
    ins["notes"] = notes
    ins["updated"] = now_ts()
    save_json(INSIGHTS, ins)
    return ins
