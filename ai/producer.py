"""Producer agent — turns a Director run (script + SEO packages) into a finished vertical Short.

    python -m ai.producer output/director/<run>.json      # default: newest run that has a script

Pipeline (each step is a "tool" the agent calls; the GPU runs ONE big model at a time):
  0. FREE GPU   unload the LLM from Ollama (8 GB card)
  1. IMAGES     SDXL (DreamShaper XL Lightning) — one 9:16 Pixar-style still per shot   → unload
  2. VOICE      Indic Parler-TTS narrator — one Hindi audio per shot + the lesson line → unload
  3. MOTION     FFmpeg Ken Burns move per shot, length = its narration + a short breath
  4. EDIT       join clips; Hindi subtitles (libass, Nirmala UI) timed to the speech; the SEO agent's
                Hindi cover text as the on-screen hook for the first seconds
  5. DELIVER    short.mp4 (1080×1920, yuv420p), cover.jpg, captions.srt, post.json (all platform texts)
Everything is cached per step, so a crash or a re-run only redoes what is missing.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio.assemble import concat, finalize, scene_clip  # noqa: E402
from studio.subtitles import timed_captions, write_ass, write_srt  # noqa: E402
from studio.utils import media_duration, run_ffmpeg  # noqa: E402

W, H, FPS = 1080, 1920, 30
STILL = {"width": 768, "height": 1344, "steps": 6, "guidance": 2.0}   # 9:16, SDXL-friendly size
MOVES = ["zoom_in", "pan_right", "zoom_out", "pan_left"]
BREATH = 0.35   # seconds of silence after each line
MAX_TRIES = 4   # image re-rolls allowed by the safety gate
TONES = {"hook": "curious, dramatic and engaging", "story": "warm, expressive storytelling",
         "lesson": "gentle, inspiring and calm"}   # Parler voice descriptions must be English
OUT = ROOT / "output" / "shorts"


SECONDARY = {"GANGA": "a mighty glowing river"}   # how a 2nd character is drawn when not the main one


def tag_visual(visual: str, bible: dict, max_chars: int = 1) -> str:
    """Replace character names with {TAGS} so every shot uses the SAME fixed adult design from the
    series bible (character consistency without any AI guessing).
    Only ONE main character per shot: with two, SDXL merged Shiva and Ganga into a single (topless)
    body. Further characters become simple words (Ganga → 'a mighty glowing river') or stay as names."""
    import unicodedata
    # old translations write "Hanumán", "Ráma", "Sítá" — strip accents or the names never match
    visual = "".join(ch for ch in unicodedata.normalize("NFKD", visual) if not unicodedata.combining(ch))
    used = []
    pairs = sorted(((a, tag) for tag, al in bible.get("aliases", {}).items() for a in al),
                   key=lambda x: -len(x[0]))  # longest first: "Lord Shiva" before "Shiva"
    for alias, tag in pairs:
        pat = rf"\b{re.escape(alias)}\b"
        if not re.search(pat, visual):
            continue
        if tag in used:
            visual = re.sub(pat, "her" if tag in ("SITA", "PARVATI", "GANGA") else "him", visual)
        elif len(used) < max_chars:
            visual = re.sub(pat, f"{{{tag}}}", visual, count=1)
            visual = re.sub(pat, "her" if tag in ("SITA", "PARVATI", "GANGA") else "him", visual)
            used.append(tag)
        elif tag in SECONDARY:
            visual = re.sub(pat, SECONDARY[tag], visual)
    return visual


class Producer:
    def __init__(self, run_path: Path):
        self.run_path = run_path
        self.run = json.loads(run_path.read_text(encoding="utf-8"))
        if "script" not in self.run:
            raise SystemExit(f"{run_path.name} has no script (rejected run)")
        self.dir = OUT / run_path.stem
        (self.dir / "work").mkdir(parents=True, exist_ok=True)
        self.timings: dict[str, float] = {}

    def ensure_seo(self):
        if "seo" in self.run:
            return
        from .seo import SEOAgent
        print("[producer] no SEO packages yet → running the SEO agent", flush=True)
        self.run["seo"] = SEOAgent(self.run.get("channel", "hi_mythology")).package(self.run)
        self.run_path.write_text(json.dumps(self.run, ensure_ascii=False, indent=2), encoding="utf-8")

    def free_gpu(self):
        from .llm import LLM
        LLM().unload()

    def images(self) -> list[Path]:
        from studio.stills import StillGenerator
        bible = json.loads((ROOT / "config" / "series_bible.json").read_text(encoding="utf-8"))
        shots = self.run["script"]["shots"]
        paths = [self.dir / "work" / f"shot{i:02d}.png" for i in range(1, len(shots) + 1)]
        if all(p.exists() for p in paths):
            return paths
        import torch
        from .safety import ImageSafety
        t = time.time()
        safety = ImageSafety()
        gen = StillGenerator(bible.get("image_model", "Lykon/dreamshaper-xl-lightning"), STILL)
        self.safety_log = []
        for i, (s, p) in enumerate(zip(shots, paths), 1):
            if p.exists():
                continue
            visual = tag_visual(s["visual"], bible)
            # "Pixar style" makes everyone childlike; block that unless the shot is about a baby
            neg = "" if re.search(r"baby|infant|child|boy|girl", visual, re.I) else "child, kid, toddler, chibi"
            print(f"   shot {i}: {visual}", flush=True)
            for attempt in range(MAX_TRIES):  # SAFETY GATE: re-roll until the classifier passes it
                gen.generate({"visual": visual, "shot": "MEDIUM"}, p, seed=1000 + i + 97 * attempt, extra_neg=neg)
                ok, score = safety.is_safe(p)
                self.safety_log.append({"shot": i, "attempt": attempt + 1, "nsfw": round(score, 3), "ok": ok})
                if ok:
                    break
                print(f"   ✗ shot {i} attempt {attempt + 1} failed safety (nsfw {score:.2f}) → new seed", flush=True)
                p.unlink()
            if not p.exists():
                raise SystemExit(f"shot {i} failed the safety check {MAX_TRIES}× — no video made. "
                                 f"Change its visual prompt: {visual}")
        del gen
        torch.cuda.empty_cache()
        self.timings["images_s"] = round(time.time() - t)
        return paths

    def voices(self) -> list[Path]:
        from studio.voices import VoiceStudio
        s = self.run["script"]
        lines = [x["narration"] for x in s["shots"]] + [s["lesson"]]
        paths = [self.dir / "work" / f"line{i:02d}.wav" for i in range(1, len(lines) + 1)]
        if all(p.exists() for p in paths):
            return paths
        import torch
        t = time.time()
        vs = VoiceStudio()
        for i, (text, p) in enumerate(zip(lines, paths)):
            tone = TONES["hook"] if i == 0 else TONES["lesson"] if i == len(lines) - 1 else TONES["story"]
            vs.speak("NARRATOR", tone, text, p, seed=42 + i)
        del vs
        torch.cuda.empty_cache()
        self.timings["voice_s"] = round(time.time() - t)
        return paths

    def edit(self, stills: list[Path], audio: list[Path]) -> Path:
        s, seo = self.run["script"], self.run["seo"]
        texts = [x["narration"] for x in s["shots"]] + [s["lesson"]]
        frames = stills + [stills[-1]]  # the lesson plays over the last image, zooming out
        clips, captions, t = [], [], 0.0
        for i, (img, wav, text) in enumerate(zip(frames, audio, texts)):
            speech = media_duration(wav)
            dur = speech + BREATH
            clip = self.dir / "work" / f"clip{i:02d}.mp4"
            if not clip.exists():
                move = "zoom_out" if i == len(texts) - 1 else MOVES[i % len(MOVES)]
                scene_clip(img, wav, clip, dur, move, W, H, FPS)
            clips.append(clip)
            captions += timed_captions(text, t, speech)
            t += dur
        raw = concat(clips, self.dir / "work" / "raw.mp4")
        hook = seo["instagram_reel"]["cover_text"]
        ass = write_ass(captions, self.dir / "work" / "subs.ass", W, H, hook=hook, hook_until=min(3.0, t))
        write_srt(captions, self.dir / "captions.srt")
        out = finalize(raw, ass, self.dir / "short.mp4")
        self.timings["duration_s"] = round(t, 1)
        return out

    def cover(self, still: Path) -> Path:
        """Vertical cover image for Instagram/Facebook: first still + the Hindi cover text."""
        ass = write_ass([], self.dir / "work" / "cover.ass", W, H,
                        hook=self.run["seo"]["instagram_reel"]["cover_text"], hook_until=5)
        # the hook fades in over 0.3 s — a single frame at t=0 would show nothing, so drop the fade
        ass.write_text(ass.read_text(encoding="utf-8-sig").replace("{\\fad(300,300)}", ""), encoding="utf-8-sig")
        out = self.dir / "cover.jpg"
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
              f"eq=contrast=1.08:saturation=1.2,ass={ass.name}")
        run_ffmpeg(["-i", still.resolve(), "-vf", vf, "-frames:v", "1", "-q:v", "2", out.resolve()],
                   cwd=ass.parent)
        return out

    def produce(self) -> Path:
        t0 = time.time()
        self.ensure_seo()
        self.free_gpu()
        print(f"[producer] {self.run['script']['title']}  ({len(self.run['script']['shots'])} shots)", flush=True)
        stills = self.images()
        print(f"[producer] images ready ({self.timings.get('images_s', 'cached')} s)", flush=True)
        audio = self.voices()
        print(f"[producer] voice ready ({self.timings.get('voice_s', 'cached')} s)", flush=True)
        video = self.edit(stills, audio)
        cover = self.cover(stills[0])
        post = {"video": video.name, "cover": cover.name, "captions": "captions.srt",
                "source": self.run["script"]["source"], "seo": self.run["seo"],
                "duration_s": self.timings.get("duration_s"), "made_from": self.run_path.name,
                "safety": getattr(self, "safety_log", []),   # every image's NSFW score (audit trail)
                "status": "waiting_for_approval"}   # Phase 5: the approval dashboard flips this
        (self.dir / "post.json").write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")
        self.timings["total_s"] = round(time.time() - t0)
        print(f"[producer] done: {video}  | {self.timings}", flush=True)
        return video


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1:
        path = Path(sys.argv[1])
    else:
        runs = [p for p in sorted((ROOT / "output" / "director").glob("*.json"))
                if "script" in json.loads(p.read_text(encoding="utf-8"))]
        path = runs[-1]
    Producer(path).produce()


if __name__ == "__main__":
    main()
