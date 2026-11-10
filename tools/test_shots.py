"""Benchmark: render a few hero shots end-to-end (voice → still → animation) and time each stage.

Run this first on any new machine to see quality + speed before rendering a whole episode.

Usage:
    python tools/test_shots.py                      # default hero shots 11 40 72 of Ep1, auto profile
    python tools/test_shots.py --shots 9 51 86 --profile gpu_24gb
    python tools/test_shots.py --skip-video         # stills + voices only
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio.utils import log, save_json  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--screenplay", type=Path, default=ROOT / "episodes" / "ep01_screenplay.json")
    ap.add_argument("--shots", type=int, nargs="+", default=[11, 40, 72])
    ap.add_argument("--profile", default=None)
    ap.add_argument("--skip-video", action="store_true")
    ap.add_argument("--skip-voice", action="store_true")
    args = ap.parse_args()

    profiles = json.loads((ROOT / "config" / "hardware_profiles.json").read_text(encoding="utf-8"))
    saved = ROOT / ".profile"
    prof_name = args.profile or (saved.read_text().strip() if saved.exists() else "laptop_6gb")
    prof = profiles[prof_name]
    bible = json.loads((ROOT / "config" / "series_bible.json").read_text(encoding="utf-8"))
    sp = json.loads(args.screenplay.read_text(encoding="utf-8"))
    shots = {s["n"]: s for a in sp["acts"] for s in a["shots"]}
    out = ROOT / "output" / "benchmark" / prof_name
    out.mkdir(parents=True, exist_ok=True)
    report = {"profile": prof_name, "shots": {}, "load_seconds": {}}
    log(f"profile: {prof_name} | shots: {args.shots}")

    # 1) voices
    if not args.skip_voice:
        t = time.time()
        from studio.voices import VoiceStudio
        vs = VoiceStudio()
        report["load_seconds"]["voice"] = round(time.time() - t)
        for n in args.shots:
            for i, (who, tone, text) in enumerate(shots[n]["lines"]):
                t = time.time()
                vs.speak(who, tone, text, out / f"shot{n:03d}_line{i}_{who}.wav")
                report["shots"].setdefault(n, {})[f"voice_{i}_s"] = round(time.time() - t, 1)
        del vs

    # 2) stills
    import torch
    t = time.time()
    from studio.stills import StillGenerator
    sg = StillGenerator(prof["image_model"], prof["image"])
    report["load_seconds"]["stills"] = round(time.time() - t)
    for n in args.shots:
        t = time.time()
        sg.generate(shots[n], out / f"shot{n:03d}.png", seed=sp["episode"] * 10000 + n)
        report["shots"].setdefault(n, {})["still_s"] = round(time.time() - t, 1)
    del sg
    torch.cuda.empty_cache()

    # 3) animation
    if not args.skip_video and prof.get("video_model"):
        from studio.animate import Animator, motion_prompt
        t = time.time()
        an = Animator(prof["video_model"], prof["video"], prof.get("offload", "model"))
        report["load_seconds"]["video"] = round(time.time() - t)
        for n in args.shots:
            t = time.time()
            an.animate(out / f"shot{n:03d}.png", motion_prompt(shots[n], bible),
                       out / f"shot{n:03d}.mp4", seed=n)
            report["shots"][n]["animate_s"] = round(time.time() - t, 1)
    elif not prof.get("video_model"):
        log("this profile has no video model — skipping animation (see hardware_profiles.json)")

    # estimate a full episode
    per_shot = sum(sum(v for k, v in s.items() if k.endswith("_s")) for s in report["shots"].values()) / len(args.shots)
    report["estimated_episode_hours"] = round(per_shot * len(shots) / 3600, 1)
    save_json(report, out / "report.json")
    log(f"avg {per_shot:.0f}s per shot → full episode ({len(shots)} shots) ≈ "
        f"{report['estimated_episode_hours']} h on this machine")
    log(f"results: {out}")


if __name__ == "__main__":
    main()
