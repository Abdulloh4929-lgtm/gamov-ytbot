"""Send the daily report (and failure alerts) to Telegram. Optional; no-op without secrets."""
import requests

from .util import env


def telegram(text):
    token, chat = env("TELEGRAM_BOT_TOKEN"), env("TELEGRAM_CHAT_ID")
    if not (token and chat):
        print(text)
        return False
    for i in range(0, len(text), 3900):
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat, "text": text[i:i + 3900], "disable_web_page_preview": True},
            timeout=30,
        )
    return True


def build_daily(state, ins, stats, totals, statuses, analytics):
    now_cut = max((v.get("ts", 0) for v in state["videos"]), default=0) - 86400
    today = [v for v in state["videos"] if v.get("ts", 0) > now_cut]
    lines = ["📊 GAMOV Shop — daily YouTube report", ""]
    if stats:
        lines.append(f"Subscribers: {stats['subscribers']:,} · Total views: {stats['views']:,} · Videos: {stats['videos']}")
    if totals:
        v7 = sum(float(r.get("views", 0)) for r in totals)
        s7 = sum(float(r.get("subscribersGained", 0)) - float(r.get("subscribersLost", 0)) for r in totals)
        m7 = sum(float(r.get("estimatedMinutesWatched", 0)) for r in totals)
        lines.append(f"Last 7 days: {v7:,.0f} views · {m7 / 60:,.0f} watch hours · {s7:+,.0f} subscribers")
    lines.append("")
    lines.append(f"Uploaded in the last 24h: {len(today)}")
    for v in today:
        s = statuses.get(v["id"], {})
        lines.append(f"• [{v['kind']}] {v['title'][:70]} — {s.get('views', 0)} views ({s.get('privacy', '?')}) https://youtu.be/{v['id']}")
    top = sorted(analytics, key=lambda r: -float(r.get("views", 0)))[:3]
    if top:
        titles = {v["id"]: v["title"] for v in state["videos"]}
        lines.append("")
        lines.append("Top videos (28 days):")
        for r in top:
            lines.append(f"• {titles.get(r['video'], r['video'])[:60]} — {int(r['views'])} views, {float(r.get('averageViewPercentage', 0)):.0f}% watched")
    best_cat = sorted(ins.get("category", {}).items(), key=lambda kv: -kv[1]["avg_views"])[:3]
    if best_cat:
        lines.append("")
        lines.append("Best categories: " + ", ".join(f"{c} ({d['avg_views']:.0f} avg)" for c, d in best_cat))
    lines.append(f"Shorts length now: {ins.get('short_seconds', 32)}s")
    errs = [e for e in state.get("errors", []) if e.get("ts", 0) > now_cut]
    if ins.get("notes") or errs:
        lines.append("")
        lines.append("⚠️ Needs attention:")
        for n in ins.get("notes", []):
            lines.append(f"• {n}")
        for e in errs[-5:]:
            lines.append(f"• {e['where']}: {e['msg'][:200]}")
    return "\n".join(lines)
