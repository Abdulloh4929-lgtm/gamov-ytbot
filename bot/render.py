"""Turn slides + voiceover + word timings into an MP4 with ffmpeg."""
import subprocess
from pathlib import Path

from .util import FONTS


def _ass_time(t):
    t = max(0.0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def captions_ass(words, path, w, h, vertical=True, offset=0.0):
    """Big centred captions, 1-3 words at a time, current word highlighted."""
    size = 92 if vertical else 76
    margin_v = int(h * (0.15 if vertical else 0.05))
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Anton,{size},&H00FFFFFF,&H0000D7FF,&H00331B0B,&H96000000,0,0,0,0,100,100,1,0,1,6,3,2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    group = []
    for wd in words:
        group.append(wd)
        txt = wd["text"]
        if len(group) >= 3 or txt.endswith((".", "!", "?", ",")) or sum(len(g["text"]) for g in group) > 16:
            lines.append(group)
            group = []
    if group:
        lines.append(group)
    events = []
    for gi, g in enumerate(lines):
        g_end = lines[gi + 1][0]["start"] if gi + 1 < len(lines) else g[-1]["end"] + 0.3
        for i, wd in enumerate(g):
            start = wd["start"]
            end = g[i + 1]["start"] if i + 1 < len(g) else g_end
            parts = []
            for j, x in enumerate(g):
                t = x["text"].upper().replace("{", "(").replace("}", ")")
                parts.append("{\\c&H0000D7FF&}" + t + "{\\c&H00FFFFFF&}" if j == i else t)
            events.append(f"Dialogue: 0,{_ass_time(start + offset)},{_ass_time(end + offset)},Cap,,0,0,0,,{{\\fad(60,0)}}" + " ".join(parts))
    Path(path).write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return path


def render(slides, durations, audio, ass_path, out_path, w, h, fps=30, zoom=True):
    """slides: list of image paths; durations: seconds for each slide."""
    inputs = []
    filters = []
    for i, (s, d) in enumerate(zip(slides, durations)):
        frames = max(2, int(round(d * fps)))
        if zoom:
            inputs += ["-i", str(s)]
            z_in = i % 2 == 0
            zexpr = "min(1+0.0006*on,1.05)" if z_in else "max(1.05-0.0006*on,1.0)"
            filters.append(
                f"[{i}:v]scale={w * 3 // 2}:{h * 3 // 2},zoompan=z='{zexpr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d={frames}:s={w}x{h}:fps={fps},setsar=1,format=yuv420p[v{i}]"
            )
        else:
            inputs += ["-loop", "1", "-t", f"{d:.3f}", "-i", str(s)]
            filters.append(f"[{i}:v]scale={w}:{h},fps={fps},setsar=1,format=yuv420p[v{i}]")
    n = len(slides)
    filters.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vc]")
    ass = str(ass_path).replace("\\", "/").replace(":", "\\:")
    fontsdir = str(FONTS).replace("\\", "/").replace(":", "\\:")
    filters.append(f"[vc]ass='{ass}':fontsdir='{fontsdir}'[vout]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error"] + inputs + ["-i", str(audio)]
    cmd += ["-filter_complex", ";".join(filters), "-map", "[vout]", "-map", f"{n}:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out_path)]
    subprocess.run(cmd, check=True)
    return out_path


def concat_audio(parts, gaps, out_path):
    """Join mp3 parts with silence gaps (seconds) between them."""
    inputs, labels = [], []
    k = 0
    for i, p in enumerate(parts):
        inputs += ["-i", str(p)]
        labels.append(f"[{k}:a]")
        k += 1
        if i < len(parts) - 1 and gaps:
            inputs += ["-f", "lavfi", "-t", f"{gaps:.2f}", "-i", "anullsrc=r=24000:cl=mono"]
            labels.append(f"[{k}:a]")
            k += 1
    filt = "".join(labels) + f"concat=n={len(labels)}:v=0:a=1[a]"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error"] + inputs +
                   ["-filter_complex", filt, "-map", "[a]", "-ar", "24000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "96k", str(out_path)],
                   check=True)
    return out_path
