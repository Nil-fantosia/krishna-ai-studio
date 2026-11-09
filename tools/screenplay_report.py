"""Turn a screenplay-v2 JSON into a readable Markdown script + runtime estimate.

Usage: python tools/screenplay_report.py episodes/ep01_screenplay.json
"""
import json
import sys
from pathlib import Path

CHARS_PER_SEC = 13.0   # typical Hindi TTS speaking speed
SILENT_SHOT = 3.0      # seconds for a shot with no dialogue
PAUSE = 0.5            # breath between lines


def shot_seconds(shot):
    if not shot["lines"]:
        return SILENT_SHOT
    return sum(len(t) / CHARS_PER_SEC + PAUSE for _, _, t in shot["lines"]) + 0.6


def main(path):
    sys.stdout.reconfigure(encoding="utf-8")
    sp = json.loads(Path(path).read_text(encoding="utf-8"))
    cast = sp["cast"]
    total, n_shots, n_lines = 0.0, 0, 0
    speakers = {}
    md = [f"# {sp['title']}", "", f"**आधार:** {sp['source']}", ""]
    for i, act in enumerate(sp["acts"], 1):
        md += [f"## अंक {i}: {act['title']}", ""]
        for s in act["shots"]:
            sec = shot_seconds(s)
            total += sec
            n_shots += 1
            md.append(f"**SHOT {s['n']}** — {s['shot']} · {s['move']} · ~{sec:.0f}s  ")
            md.append(f"*{s['visual']}*  ")
            for who, tone, text in s["lines"]:
                n_lines += 1
                speakers[who] = speakers.get(who, 0) + 1
                md.append(f"> **{cast[who]['name']}** *({tone})*: {text}  ")
            cues = " · ".join(x for x in [f"🔊 {s['sfx']}" if s.get("sfx") else "",
                                           f"🎵 {s['music']}" if s.get("music") else ""] if x)
            if cues:
                md.append(cues)
            md.append("")
    summary = (f"**{n_shots} shots · {n_lines} dialogue lines · ~{total / 60:.1f} min**  \n"
               + "Voices: " + ", ".join(f"{cast[k]['name']} ({v})" for k, v in
                                         sorted(speakers.items(), key=lambda x: -x[1])))
    md.insert(4, summary + "\n")
    out = Path(path).with_name(f"SCREENPLAY_EP{sp['episode']:02d}.md")
    out.write_text("\n".join(md), encoding="utf-8")
    print(summary)
    print(f"→ {out}")


if __name__ == "__main__":
    main(sys.argv[1])
