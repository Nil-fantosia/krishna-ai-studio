"""Shorts cutter: builds vertical 9:16 clips (YouTube Shorts / Instagram Reels / FB Reels)
from chosen scenes, with a hook title on top and big captions."""
from pathlib import Path

from .assemble import scene_clip, concat, finalize
from .subtitles import timed_captions, write_ass
from .utils import log

W, H = 1080, 1920


def build_short(short: dict, scenes: dict, assets: dict, outdir: Path, fps: int, tail: float) -> Path:
    workdir = outdir / short["slug"]
    workdir.mkdir(parents=True, exist_ok=True)
    clips, captions, t = [], [], 0.0
    for sid in short["scenes"]:
        a = assets[sid]
        dur = a["speech"] + tail
        clip = workdir / f"v_scene{sid:02d}.mp4"
        scene_clip(a["image"], a["audio"], clip, dur, scenes[sid]["camera"], W, H, fps)
        clips.append(clip)
        captions += timed_captions(scenes[sid]["narration"], t, a["speech"])
        t += dur
    if t > 90:
        log(f"warning: {short['slug']} is {t:.0f}s — consider trimming for better retention")
    raw = concat(clips, workdir / "raw.mp4")
    ass = write_ass(captions, workdir / "subs.ass", W, H, hook=short["hook"], hook_until=t)
    out = outdir / f"{short['slug']}.mp4"
    finalize(raw, ass, out)
    return out
