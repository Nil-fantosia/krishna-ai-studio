"""Render a full episode + Shorts + thumbnail + YouTube metadata from an episode JSON.

Usage:
    python run_episode.py episodes/ep01_krishna_janm.json
    python run_episode.py episodes/ep01_krishna_janm.json --skip-shorts
"""
import argparse
import sys
import time
from pathlib import Path

from studio.images import build_prompt, generate_image
from studio.voice import synthesize
from studio.subtitles import timed_captions, write_ass, write_srt, write_thumbnail_ass
from studio.assemble import scene_clip, concat, finalize, render_thumbnail
from studio.shorts import build_short
from studio.seo import episode_metadata, short_metadata
from studio.utils import load_json, save_json, media_duration, log

ROOT = Path(__file__).parent


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("episode", type=Path)
    ap.add_argument("--skip-shorts", action="store_true")
    ap.add_argument("--music", type=Path, default=None, help="optional royalty-free background track")
    ap.add_argument("--out", type=Path, default=ROOT / "output", help="output root folder")
    ap.add_argument("--images", choices=["local", "api"], default="local",
                    help="local = SDXL on your GPU (best, free); api = free web API (watermarked)")
    args = ap.parse_args()

    local_gen = None
    if args.images == "local":
        from studio.local_images import LocalImageGenerator
        local_gen = LocalImageGenerator()

    t0 = time.time()
    bible = load_json(ROOT / "config" / "series_bible.json")
    ep = load_json(args.episode)
    v = bible["video"]
    W, H, FPS, TAIL = v["width"], v["height"], v["fps"], v["scene_tail_seconds"]

    out = args.out / ep["slug"]
    for sub in ("images", "audio", "clips"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    music = args.music or next((ROOT / "assets" / "music").glob("*.mp3"), None) \
        if (ROOT / "assets" / "music").exists() else args.music

    # 1) assets: images + voice for every scene
    assets = {}
    for s in ep["scenes"]:
        sid = s["id"]
        prompt, seed = build_prompt(s["visual"], bible), ep["episode"] * 1000 + sid
        img_path = out / "images" / f"scene{sid:02d}.jpg"
        if local_gen:
            img = local_gen.generate(prompt, img_path, seed)
        else:
            img = generate_image(prompt, img_path, W, H, seed=seed)
        voice = s.get("voice", bible["voice"]["narrator"])
        aud = synthesize(s["narration"], out / "audio" / f"scene{sid:02d}.mp3", voice,
                         rate=bible["voice"]["rate"], pitch=s.get("pitch", bible["voice"]["pitch"]))
        assets[sid] = {"image": img, "audio": aud, "speech": media_duration(aud)}

    # 2) main episode
    clips, captions, starts, t = [], [], {}, 0.0
    for s in ep["scenes"]:
        a = assets[s["id"]]
        dur = a["speech"] + TAIL
        clip = out / "clips" / f"scene{s['id']:02d}.mp4"
        scene_clip(a["image"], a["audio"], clip, dur, s["camera"], W, H, FPS)
        log(f"clip ok: {clip.name} ({dur:.1f}s)")
        clips.append(clip)
        starts[s["id"]] = t
        captions += timed_captions(s["narration"], t, a["speech"])
        t += dur
    raw = concat(clips, out / "raw.mp4")
    ass = write_ass(captions, out / "subs.ass", W, H)
    write_srt(captions, out / f"{ep['slug']}.hi.srt")
    final = finalize(raw, ass, out / f"{ep['slug']}.mp4", music=music)
    raw.unlink()

    # 3) thumbnail
    th = ep["thumbnail"]
    tass = write_thumbnail_ass(th["text"], out / "thumb.ass")
    render_thumbnail(assets[th["scene"]]["image"], tass, out / "thumbnail.jpg")

    # 4) SEO metadata
    meta = episode_metadata(ep, bible, starts)
    meta["video_file"] = final.name
    meta["captions_file"] = f"{ep['slug']}.hi.srt"
    meta["thumbnail_file"] = "thumbnail.jpg"
    meta["shorts"] = []

    # 5) shorts / reels
    if not args.skip_shorts:
        scenes = {s["id"]: s for s in ep["scenes"]}
        sdir = out / "shorts"
        for sh in ep.get("shorts", []):
            path = build_short(sh, scenes, assets, sdir, FPS, TAIL)
            meta["shorts"].append({"file": f"shorts/{path.name}", **short_metadata(sh, ep, bible)})
            log(f"short ok: {path.name}")

    save_json(meta, out / "youtube_metadata.json")
    (out / "description.txt").write_text(meta["description"], encoding="utf-8")
    log(f"DONE in {time.time() - t0:.0f}s — episode length {t / 60:.1f} min → {out}")


if __name__ == "__main__":
    main()
