"""Free neural voiceover with edge-tts, plus word timings for burned-in captions."""
import asyncio
import json
import subprocess


async def _speak(text, voice, mp3_path, rate):
    import edge_tts

    try:
        com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    except TypeError:  # older edge-tts without the boundary argument
        com = edge_tts.Communicate(text, voice, rate=rate)
    words = []
    with open(mp3_path, "wb") as f:
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                start = chunk["offset"] / 1e7
                dur = chunk["duration"] / 1e7
                words.append({"text": chunk["text"], "start": start, "end": start + dur, "kind": chunk["type"]})
    return words


def duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(json.loads(out.stdout)["format"]["duration"])


def speak(text, voice, mp3_path, rate="+6%"):
    words = asyncio.run(_speak(text, voice, mp3_path, rate))
    if words and all(w["kind"] == "SentenceBoundary" for w in words):
        words = _split_sentences(words)
    return words, duration(mp3_path)


def _split_sentences(sentences):
    """Spread a sentence's time over its words when only sentence timings exist."""
    out = []
    for s in sentences:
        ws = s["text"].split()
        if not ws:
            continue
        total = sum(len(w) + 1 for w in ws)
        t = s["start"]
        span = s["end"] - s["start"]
        for w in ws:
            d = span * (len(w) + 1) / total
            out.append({"text": w, "start": t, "end": t + d, "kind": "WordBoundary"})
            t += d
    return out


def silent(seconds, mp3_path, text=""):
    """Offline fallback used in tests: silence with evenly spaced fake word timings."""
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
         "-t", f"{seconds:.2f}", "-c:a", "libmp3lame", "-b:a", "64k", str(mp3_path)],
        check=True,
    )
    ws = text.split() or ["…"]
    step = seconds / len(ws)
    return [{"text": w, "start": i * step, "end": (i + 1) * step, "kind": "WordBoundary"} for i, w in enumerate(ws)], seconds
