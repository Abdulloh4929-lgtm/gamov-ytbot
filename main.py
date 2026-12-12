"""ytbot entry point.

python main.py short     # make + upload one Short
python main.py long      # make + upload one long top-list video
python main.py report    # learn from analytics + send the daily report
python main.py test      # offline render test (no network, no upload)
"""
import random
import sys
import traceback
from datetime import datetime, timezone

from bot import brain, render, report, script, slides, tts
from bot.util import OUT_DIR, env, load_config, money, now_ts, short_name


def _voice(cfg):
    pool = cfg.get("voices_rotation") or [cfg["voice"]]
    return random.choice(pool)


def build_short(product, cfg, ins, pattern, offline=False):
    OUT_DIR.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    s = script.short_script(product, cfg, pattern)
    mp3 = OUT_DIR / f"short_{stamp}.mp3"
    if offline:
        words, dur = tts.silent(min(len(s["script"].split()) / 2.6, 40), mp3, s["script"])
    else:
        words, dur = tts.speak(s["script"], _voice(cfg), mp3)
    W, H = cfg["short"]["width"], cfg["short"]["height"]
    imgs = product["images"][: cfg["short"]["max_images"]]
    n = max(1, min(len(imgs), int(dur // 5) or 1))
    imgs = imgs[:n]
    paths = []
    for i, url in enumerate(imgs):
        im = slides.short_slide(product, url, W, H)
        pth = OUT_DIR / f"short_{stamp}_{i}.jpg"
        im.save(pth, quality=92)
        paths.append(pth)
    total = dur + 0.6
    durs = [total / len(paths)] * len(paths)
    ass = render.captions_ass(words, OUT_DIR / f"short_{stamp}.ass", W, H, vertical=True)
    mp4 = OUT_DIR / f"short_{stamp}.mp4"
    render.render(paths, durs, mp3, ass, mp4, W, H)
    thumb = slides.thumbnail([product], f"{money(product['price'])} {short_name(product['title'], 2)}", product["accent"], OUT_DIR / f"short_{stamp}_thumb.jpg")
    title = s["title"]
    desc = script.description([product], cfg, "short") + "\n\n#Shorts #" + product["type"].replace(" ", "").replace("&", "")
    return {"video": mp4, "thumb": thumb, "title": title, "description": desc, "tags": script.tags([product], s.get("keywords")), "seconds": round(total, 1)}


def build_long(category, group, cfg, pattern, offline=False):
    OUT_DIR.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    W, H = cfg["long"]["width"], cfg["long"]["height"]
    ls = script.long_script(group, category, cfg, pattern)
    voice = _voice(cfg)
    parts = [ls["intro"]] + ls["segments"] + [ls["outro"]]
    mp3s, words_all, slide_paths, slide_durs = [], [], [], []
    gap = 0.35
    t = 0.0
    accent = group[0]["accent"]
    for idx, text in enumerate(parts):
        mp3 = OUT_DIR / f"long_{stamp}_{idx}.mp3"
        if offline:
            words, dur = tts.silent(min(len(text.split()) / 2.6, 30), mp3, text)
        else:
            words, dur = tts.speak(text, voice, mp3)
        for w in words:
            words_all.append({**w, "start": w["start"] + t, "end": w["end"] + t})
        seg_len = dur + (gap if idx < len(parts) - 1 else 0.8)
        if idx == 0:
            im = slides.title_card(ls["title"], f"{len(group)} picks · free tracked shipping · links below", accent, W, H)
            pth = OUT_DIR / f"long_{stamp}_intro.jpg"
            im.save(pth, quality=92)
            slide_paths.append(pth)
            slide_durs.append(seg_len)
        elif idx == len(parts) - 1:
            im = slides.title_card("Links in the description", "Subscribe for new finds every week", accent, W, H)
            pth = OUT_DIR / f"long_{stamp}_outro.jpg"
            im.save(pth, quality=92)
            slide_paths.append(pth)
            slide_durs.append(seg_len)
        else:
            p = group[idx - 1]
            rank = len(group) - idx + 1
            urls = p["images"][: cfg["long"]["max_images_per_product"]]
            for j, url in enumerate(urls):
                im = slides.long_slide(p, url, rank, len(group), W, H)
                pth = OUT_DIR / f"long_{stamp}_{idx}_{j}.jpg"
                im.save(pth, quality=92)
                slide_paths.append(pth)
                slide_durs.append(seg_len / len(urls))
        mp3s.append(mp3)
        t += seg_len
    audio = render.concat_audio(mp3s, gap, OUT_DIR / f"long_{stamp}.mp3")
    ass = render.captions_ass(words_all, OUT_DIR / f"long_{stamp}.ass", W, H, vertical=False)
    mp4 = OUT_DIR / f"long_{stamp}.mp4"
    render.render(slide_paths, slide_durs, audio, ass, mp4, W, H)
    headline = f"Top {len(group)} {category.split('&')[0].strip()}"
    thumb = slides.thumbnail(group, headline, accent, OUT_DIR / f"long_{stamp}_thumb.jpg")
    desc = script.description(group, cfg, "long")
    chapters = ["", "Chapters:", "0:00 Intro"]
    tt = slide_durs[0]
    k = 1
    for idx in range(1, len(parts) - 1):
        p = group[idx - 1]
        n_slides = len(p["images"][: cfg["long"]["max_images_per_product"]])
        chapters.append(f"{int(tt // 60)}:{int(tt % 60):02d} #{len(group) - idx + 1} {short_name(p['title'], 5)}")
        tt += sum(slide_durs[k:k + n_slides])
        k += n_slides
    desc = desc + "\n" + "\n".join(chapters)
    return {"video": mp4, "thumb": thumb, "title": ls["title"], "description": desc[:4950], "tags": script.tags(group), "seconds": round(t, 1)}


def run(kind):
    cfg = load_config()
    state = brain.load_state()
    ins = brain.load_insights()
    from bot import products, youtube

    catalog, errs = products.load_catalog(cfg)
    for e in errs:
        state["errors"].append({"ts": now_ts(), "where": "catalog", "msg": e})
    if not catalog:
        state["errors"].append({"ts": now_ts(), "where": kind, "msg": "No sellable products found (all sold out or stores unreachable)."})
        brain.save_state(state)
        report.telegram("⚠️ ytbot: no sellable products found, nothing uploaded.")
        return
    pattern = brain.pick_pattern(kind, ins, cfg.get("exploration", 0.3))
    if kind == "short":
        cfg["short"]["target_seconds"] = ins.get("short_seconds", cfg["short"]["target_seconds"])
        product = brain.pick_short_product(catalog, state, ins, cfg)
        if not product:
            report.telegram("⚠️ ytbot: every product was posted recently; skipping this Short.")
            return
        built = build_short(product, cfg, ins, pattern)
        meta = {"category": product["type"], "store": product["store_key"], "products": [product["uid"]]}
    else:
        category, group = brain.pick_long_group(catalog, state, ins, cfg)
        if not group:
            report.telegram("⚠️ ytbot: not enough products for a long video today.")
            return
        built = build_long(category, group, cfg, pattern)
        meta = {"category": category, "store": "mixed" if len({p['store_key'] for p in group}) > 1 else group[0]["store_key"], "products": [p["uid"] for p in group]}
    res = youtube.upload(built["video"], built["title"], built["description"], built["tags"], cfg, thumbnail=built["thumb"])
    state["videos"].append({"id": res["id"], "kind": kind, "title": built["title"], "pattern": pattern, "ts": now_ts(), "seconds": built["seconds"], **meta})
    for uid in meta["products"]:
        state["posted"][uid] = now_ts()
    if res.get("thumbnail") not in (None, True):
        state["errors"].append({"ts": now_ts(), "where": "thumbnail", "msg": str(res["thumbnail"])})
    brain.save_state(state)
    print(f"Uploaded {kind}: https://youtu.be/{res['id']} ({res.get('privacy')})")


def daily_report():
    from bot import youtube

    state = brain.load_state()
    stats, totals, statuses, analytics = None, [], {}, []
    try:
        stats = youtube.channel_stats()
        totals = youtube.daily_totals(7)
        statuses = youtube.video_status([v["id"] for v in state["videos"][-60:]])
        analytics = youtube.video_analytics(28)
    except Exception as e:
        state["errors"].append({"ts": now_ts(), "where": "analytics", "msg": str(e)})
    ins = brain.learn(state, analytics, statuses)
    brain.save_state(state)
    report.telegram(report.build_daily(state, ins, stats, totals, statuses, analytics))


def offline_test():
    """Render one Short and one long video from synthetic products, no network."""
    from PIL import Image, ImageDraw

    cfg = load_config()
    OUT_DIR.mkdir(exist_ok=True)
    demo = []
    colors = [(240, 120, 80), (80, 160, 240), (120, 200, 140), (230, 190, 70), (180, 120, 220)]
    for i in range(5):
        pth = OUT_DIR / f"demo_{i}.png"
        im = Image.new("RGB", (1000, 1000), (245, 246, 248))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([220, 180, 780, 820], 80, fill=colors[i])
        d.ellipse([400, 360, 600, 560], fill=(255, 255, 255))
        im.save(pth)
        demo.append({
            "uid": f"demo:{i}", "id": i, "store_key": "gamov" if i % 2 else "mlh",
            "store_name": "GAMOV" if i % 2 else "Merry Little Home", "accent": "#F5B700" if i % 2 else "#3B82F6",
            "domain": "https://example.com", "handle": f"demo-{i}", "url": f"https://example.com/products/demo-{i}",
            "title": f"Wireless Charging Station {i + 1} in 1 Foldable Magnetic Stand", "raw_title": "", "type": "Mobile Accessories",
            "vendor": "Demo", "tags": ["charger"], "price": 39.99 + i * 10, "compare_at": 59.99 + i * 10,
            "images": [str(pth), str(pth)], "description": "Charges phone, earbuds and watch at once. Folds flat for travel.",
            "bullets": ["Charges your phone, earbuds and watch at the same time", "Folds flat so it fits in a bag", "15W fast wireless charging"],
        })
    ins = brain.load_insights()
    s = build_short(demo[0], cfg, ins, "price_hook", offline=True)
    l = build_long("Mobile Accessories", demo, cfg, "top_under", offline=True)
    print("SHORT", s["video"], s["seconds"], "\nLONG", l["video"], l["seconds"])
    print(l["description"][-400:])


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "short"
    try:
        if cmd in ("short", "long"):
            run(cmd)
        elif cmd == "report":
            daily_report()
        elif cmd == "test":
            offline_test()
        else:
            print(__doc__)
    except Exception as e:
        tb = traceback.format_exc()
        print(tb)
        if cmd != "test":
            st = brain.load_state()
            st["errors"].append({"ts": now_ts(), "where": cmd, "msg": f"{e}"[:500]})
            brain.save_state(st)
            report.telegram(f"❌ ytbot {cmd} failed: {str(e)[:500]}")
        sys.exit(1)
