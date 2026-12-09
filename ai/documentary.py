"""Documentary engine — "museum documentary" style Shorts made 100% in code (free, local).

    python -m ai.documentary episodes/docs/jatayu_short.json

A plan (JSON) lists scenes: public-domain paintings / an old map (Wikimedia Commons), a shadow-puppet
scene, a framed artwork and an end card, each with its Hindi narration. The engine:
  1. downloads the artworks (licence must be public domain / CC0) and keeps a credits file,
  2. speaks each sentence with Indic Parler-TTS (local), and times every scene to its voice,
  3. synthesises a tanpura drone + whooshes in numpy (no music licence needed),
  4. renders every frame of ai/static/doc_render.html in headless Chrome (camera moves, typewriter
     labels, hand-drawn circles, animated map route, film grain) and pipes them into FFmpeg,
  5. burns Hindi subtitles with libass (Nirmala UI) → yuv420p MP4.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from studio.subtitles import timed_captions, write_ass, write_srt
from studio.utils import FFMPEG, media_duration

from . import commons

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = Path(__file__).resolve().parent / "static" / "doc_render.html"
SR = 44100
GAP = 0.28        # silence between sentences inside a scene
LEAD, TAIL = 0.35, 0.55


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[।?!])\s+", text) if s.strip()]


class Documentary:
    def __init__(self, plan_path: Path):
        self.plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
        self.dir = ROOT / "output" / "docs" / self.plan["id"]
        self.work = self.dir / "work"
        self.work.mkdir(parents=True, exist_ok=True)
        f = self.plan["format"]
        self.W, self.H, self.FPS = f["w"], f["h"], f["fps"]
        self.timings: dict[str, float] = {}

    # 1 ── artworks ─────────────────────────────────────────────────────────────────────────
    def images(self) -> dict:
        credits = {}
        for key, spec in self.plan["images"].items():
            meta = commons.download(spec["title"], self.dir / "src" / f"{key}.jpg", spec.get("width"))
            credits[key] = {k: meta[k] for k in ("title", "artist", "date", "license", "credit", "page")}
            print(f"   image {key}: {meta['license']} · {meta['artist'][:40]}", flush=True)
        (self.dir / "credits.json").write_text(json.dumps(credits, ensure_ascii=False, indent=2), encoding="utf-8")
        return credits

    # 2 ── voice ────────────────────────────────────────────────────────────────────────────
    def voices(self) -> list[list[Path]]:
        plan = [[self.work / f"s{i:02d}_{j}.wav" for j, _ in enumerate(sentences(sc["text"]))]
                for i, sc in enumerate(self.plan["scenes"])]
        if not all(p.exists() for ps in plan for p in ps):
            self._speak(plan)
        speed = self.plan.get("voice_speed", 1.0)
        if speed == 1.0:
            return plan
        fast = [[p.with_name(p.stem + "_f.wav") for p in ps] for ps in plan]   # the slow narrator, a bit faster
        for ps, fs in zip(plan, fast):
            for p, f in zip(ps, fs):
                if not f.exists():
                    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", str(p),
                                    "-af", f"atempo={speed}", "-ar", str(SR), str(f)], check=True)
        return fast

    def _speak(self, plan: list[list[Path]]) -> None:
        import torch
        from studio.voices import VoiceStudio
        try:
            from .llm import LLM
            LLM().unload()   # free the GPU from Ollama
        except Exception:  # noqa: BLE001
            pass
        t = time.time()
        vs = VoiceStudio()
        vs.cfg["voices"]["DOC"] = self.plan["voice"]
        for i, sc in enumerate(self.plan["scenes"]):
            for j, text in enumerate(sentences(sc["text"])):
                vs.speak("DOC", sc.get("tone", "serious storytelling"), text, plan[i][j], seed=7 + 13 * i + j)
        del vs
        torch.cuda.empty_cache()
        self.timings["voice_s"] = round(time.time() - t)
        return plan

    # 3 ── timeline: every scene lasts as long as its narration ───────────────────────────
    def timeline(self, wavs: list[list[Path]]) -> list[dict]:
        t, out = LEAD, []
        for sc, ws in zip(self.plan["scenes"], wavs):
            durs = [media_duration(w) for w in ws]
            speech = sum(durs) + GAP * (len(durs) - 1)
            dur = max(speech + 0.7, sc.get("min_dur", 0))
            if sc["type"] == "end":
                dur += 1.5
            out.append({**sc, "t0": round(t, 3), "t1": round(t + dur, 3), "voice_at": t + 0.2, "durs": durs})
            t += dur
        self.total = t + TAIL
        return out

    # 4 ── audio: voice + tanpura drone + whooshes ──────────────────────────────────────────
    @staticmethod
    def _read(path: Path) -> np.ndarray:
        import soundfile as sf
        a, sr = sf.read(path, dtype="float32")
        if a.ndim > 1:
            a = a.mean(axis=1)
        assert sr == SR, f"{path} is {sr} Hz"
        return a

    @staticmethod
    def tanpura(seconds: float, tonic: float = 138.59) -> np.ndarray:
        """Synthesised tanpura: Pa–Sa–Sa–low Sa plucks with rich, slowly decaying harmonics."""
        n = int(seconds * SR)
        out = np.zeros(n + SR * 6, dtype=np.float32)
        t = np.arange(int(SR * 6)) / SR
        notes = [tonic * 0.75, tonic, tonic, tonic / 2]
        rng = np.random.default_rng(3)
        plucks = []
        for f0 in notes:   # one pluck per string, reused
            s = np.zeros_like(t)
            for hn in range(1, 24):   # brighter, buzzing upper harmonics = the tanpura "jawari"
                amp = (1 / hn ** 0.85) * (1 + 0.6 * np.sin(2 * np.pi * (0.35 + hn * 0.02) * t + hn))
                s += amp * np.sin(2 * np.pi * f0 * hn * (1 + 0.0004 * hn) * t + rng.random() * 6.28) * np.exp(-t / (4.2 - hn * 0.1))
            plucks.append((s * np.minimum(t / 0.01, 1)).astype(np.float32))
        k, step = 0, 0.78
        while k * step * SR < n:
            i0 = int(k * step * SR)
            out[i0:i0 + len(plucks[k % 4])] += plucks[k % 4]
            k += 1
        out = out[:n]
        pad = 0.5 * np.sin(2 * np.pi * tonic / 2 * np.arange(n) / SR) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.07 * np.arange(n) / SR))
        out = out + pad.astype(np.float32)
        out = np.convolve(out, np.ones(6) / 6, mode="same")   # soften
        return out / (np.abs(out).max() + 1e-9)

    @staticmethod
    def whoosh(d: float = 0.9) -> np.ndarray:
        n = int(d * SR)
        x = np.random.default_rng(5).standard_normal(n).astype(np.float32)
        y, a = np.zeros(n, np.float32), 0.0
        cut = np.linspace(0.02, 0.25, n) * np.sin(np.linspace(0, np.pi, n)) + 0.01   # sweeping low-pass
        for i in range(n):
            a += cut[i] * (x[i] - a)
            y[i] = a
        env = np.sin(np.linspace(0, np.pi, n)) ** 2
        return y * env / (np.abs(y).max() + 1e-9)

    @staticmethod
    def boom(d: float = 1.6) -> np.ndarray:
        t = np.arange(int(d * SR)) / SR
        x = np.sin(2 * np.pi * (55 - 15 * t) * t) * np.exp(-t * 3) + 0.4 * np.random.default_rng(1).standard_normal(len(t)) * np.exp(-t * 18)
        return (x / np.abs(x).max()).astype(np.float32)

    def audio(self, tl: list[dict], wavs: list[list[Path]]) -> Path:
        import soundfile as sf
        n = int(self.total * SR) + SR
        voice, sfx = np.zeros(n, np.float32), np.zeros(n, np.float32)
        for sc, ws in zip(tl, wavs):
            t = sc["voice_at"]
            for w, d in zip(ws, sc["durs"]):
                a = self._read(w)
                i0 = int(t * SR)
                voice[i0:i0 + len(a)] += a[: n - i0]
                t += d + GAP
        wh, bm = self.whoosh(), self.boom()
        for sc in tl[1:]:
            i0 = max(0, int((sc["t0"] - 0.45) * SR))
            sfx[i0:i0 + len(wh)] += 0.35 * wh[: n - i0]
            if sc["type"] == "shadow":
                i1 = int((sc["t0"] + min((sc["t1"] - sc["t0"]) * 0.48, 2.6)) * SR)
                sfx[i1:i1 + len(bm)] += 0.6 * bm[: n - i1]
        music = self.tanpura(n / SR)
        fade = np.minimum(1, np.minimum(np.arange(n) / (SR * 1.5), (n - np.arange(n)) / (SR * 2.5)))
        mix = voice + 0.22 * sfx + 0.075 * music * fade
        mix /= max(1.0, np.abs(mix).max() / 0.95)
        out = self.work / "audio.wav"
        sf.write(out, mix, SR)
        return out

    # 5 ── subtitles ────────────────────────────────────────────────────────────────────────
    def subtitles(self, tl: list[dict]) -> Path:
        caps, all_caps = [], []
        for sc in tl:
            t = sc["voice_at"]
            for text, d in zip(sentences(sc["text"]), sc["durs"]):
                c = timed_captions(text, t, d)
                all_caps += c
                if not sc.get("no_subs"):
                    caps += c
                t += d + GAP
        write_srt(all_caps, self.dir / "captions.srt")
        return write_ass(caps, self.work / "subs.ass", self.W, self.H)

    # 6 ── frames: headless Chrome renders the HTML scene graph at time t ─────────────────────
    def page(self, tl: list[dict]) -> Path:
        scenes = []
        for sc in tl:
            img = sc.get("img")
            scenes.append({**{k: v for k, v in sc.items() if k not in ("durs", "text")},
                           "src": f"../src/{img}.jpg" if img else None,
                           "caption": self.plan["images"].get(img, {}).get("caption", "") if img else ""})
        data = {"w": self.W, "h": self.H, "fps": self.FPS, "source": self.plan["source"], "scenes": scenes}
        html = TEMPLATE.read_text(encoding="utf-8").replace("/*PLAN*/null", json.dumps(data, ensure_ascii=False))
        out = self.work / "render.html"
        out.write_text(html, encoding="utf-8")
        return out

    def render(self, page: Path, audio: Path, ass: Path, preview: list[float] | None = None) -> Path:
        from playwright.sync_api import sync_playwright
        out = self.dir / f"{self.plan['id']}.mp4"
        frames = int(self.total * self.FPS)
        t0 = time.time()
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome", headless=False, args=["--headless=new"])
            pg = b.new_page(viewport={"width": self.W, "height": self.H})
            pg.goto(page.resolve().as_uri())
            pg.evaluate("ready")
            if preview:   # quick still checks, no video
                for t in preview:
                    pg.evaluate(f"render({t})")
                    pg.screenshot(path=str(self.work / f"preview_{t:05.1f}.jpg"), type="jpeg", quality=85)
                b.close()
                return self.work
            cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", str(self.FPS),
                   "-c:v", "mjpeg", "-i", "-", "-i", str(audio.resolve()), "-vf", f"ass={ass.name}",
                   "-c:v", "libx264", "-preset", "medium", "-crf", "22", "-maxrate", "9M", "-bufsize", "18M",   # film grain → cap the bitrate
                   "-pix_fmt", "yuv420p", "-color_range", "tv",
                   "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out.resolve())]
            ff = subprocess.Popen(cmd, stdin=subprocess.PIPE, cwd=ass.parent)
            for f in range(frames):
                pg.evaluate(f"render({f / self.FPS})")
                ff.stdin.write(pg.screenshot(type="jpeg", quality=92))
                if f % (self.FPS * 10) == 0:
                    print(f"   frame {f}/{frames}", flush=True)
            pg.evaluate(f"render({tl_cover(self)})")
            pg.screenshot(path=str(self.dir / "cover.jpg"), type="jpeg", quality=92)
            b.close()
            ff.stdin.close()
            if ff.wait() != 0:
                raise RuntimeError("FFmpeg failed while encoding frames")
        self.timings["render_s"] = round(time.time() - t0)
        return out

    def make(self, preview: list[float] | None = None) -> Path:
        t = time.time()
        print(f"[doc] {self.plan['title']} — {len(self.plan['scenes'])} scenes", flush=True)
        self.images()
        wavs = self.voices()
        self.tl = self.timeline(wavs)
        print(f"[doc] timeline {self.total:.1f} s; voice {self.timings.get('voice_s', 'cached')} s", flush=True)
        audio, ass, page = self.audio(self.tl, wavs), self.subtitles(self.tl), self.page(self.tl)
        out = self.render(page, audio, ass, preview)
        self.timings["total_s"] = round(time.time() - t)
        (self.dir / "timeline.json").write_text(json.dumps(
            [{k: s[k] for k in ("type", "t0", "t1", "text")} for s in self.tl], ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[doc] done: {out} | {self.timings}", flush=True)
        return out


def tl_cover(doc: Documentary) -> float:
    s = doc.tl[0]
    return round(s["t0"] + (s["t1"] - s["t0"]) * 0.75, 2)   # hook scene with both hook lines visible


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    plan = Path(next((a for a in args if a.endswith(".json")), ROOT / "episodes" / "docs" / "jatayu_short.json"))
    prev = [float(x) for x in args[args.index("--preview") + 1].split(",")] if "--preview" in args else None
    Documentary(plan).make(prev)


if __name__ == "__main__":
    main()
