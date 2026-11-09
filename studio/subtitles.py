"""Subtitles: split Hindi narration into caption lines and time them against the audio.

Writes .ass (burned into video with correct Devanagari shaping via libass) and
.srt (uploaded to YouTube as closed captions, which also helps search).
"""
import re
from pathlib import Path

FONT = "Nirmala UI"  # ships with Windows, full Devanagari support


def split_captions(text: str, max_chars: int = 48) -> list[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[।?!])\s+", text) if s.strip()]
    lines = []
    for s in sentences:
        if len(s) <= max_chars:
            lines.append(s)
            continue
        # break long sentences at commas, then by words
        buf = ""
        for part in re.split(r"(?<=,)\s+", s):
            for word in part.split():
                if len(buf) + len(word) + 1 > max_chars and buf:
                    lines.append(buf)
                    buf = word
                else:
                    buf = f"{buf} {word}".strip()
        if buf:
            lines.append(buf)
    return lines


def timed_captions(text: str, start: float, speech_dur: float) -> list[tuple[float, float, str]]:
    """Distribute speech time across lines proportional to their length."""
    lines = split_captions(text)
    total = sum(len(l) for l in lines) or 1
    out, t = [], start
    for line in lines:
        d = speech_dur * len(line) / total
        out.append((t, t + d, line))
        t += d
    return out


def _ass_time(t: float) -> str:
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_ass(captions, out: Path, width: int, height: int, hook: str | None = None,
              hook_until: float = 0) -> Path:
    vertical = height > width
    size = 66 if vertical else 54
    margin_v = 420 if vertical else 60
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{FONT},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,{margin_v},1
Style: Hook,{FONT},{int(size * 1.25)},&H0000D7FF,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,5,3,8,50,50,{250 if vertical else 60},1
Style: Thumb,{FONT},150,&H0000D7FF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,10,6,1,90,60,90,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    if hook:
        events.append(f"Dialogue: 1,{_ass_time(0)},{_ass_time(hook_until)},Hook,,0,0,0,,{{\\fad(300,300)}}{hook}")
    for a, b, text in captions:
        events.append(f"Dialogue: 0,{_ass_time(a)},{_ass_time(b)},Default,,0,0,0,,{text}")
    out.write_text(header + "\n".join(events) + "\n", encoding="utf-8-sig")
    return out


def write_srt(captions, out: Path) -> Path:
    blocks = [f"{i}\n{_srt_time(a)} --> {_srt_time(b)}\n{text}\n"
              for i, (a, b, text) in enumerate(captions, 1)]
    out.write_text("\n".join(blocks), encoding="utf-8")
    return out


def write_thumbnail_ass(text: str, out: Path, width: int = 1920, height: int = 1080) -> Path:
    write_ass([], out, width, height)
    with out.open("a", encoding="utf-8") as f:
        f.write(f"Dialogue: 0,0:00:00.00,0:00:05.00,Thumb,,0,0,0,,{text}\n")
    return out
