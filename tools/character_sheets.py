"""Generate character design options (reference sheets) on the local GPU.

Each character gets N candidates from different seeds, plus a labelled contact sheet.
You pick the best one per character; it becomes the identity reference (IP-Adapter)
for every shot in the series, so the character looks the same everywhere.

Usage:
    python tools/character_sheets.py                 # all characters, 4 options each
    python tools/character_sheets.py KANSA DEVAKI -n 6
"""
import argparse
import json
import os
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HF_HOME", str(ROOT.parent / ".cache" / "hf"))
os.environ.setdefault("HF_TOKEN_PATH", str(Path.home() / ".cache" / "huggingface" / "token"))  # token from `hf auth login`

MODEL = "Lykon/dreamshaper-xl-lightning"


def load_pipe():
    import torch
    from diffusers import StableDiffusionXLPipeline, DPMSolverMultistepScheduler

    pipe = StableDiffusionXLPipeline.from_pretrained(MODEL, torch_dtype=torch.float16, variant="fp16")
    # DPM++ SDE Karras — the sampler DreamShaper XL Lightning is tuned for
    pipe.scheduler = DPMSolverMultistepScheduler.from_config(
        pipe.scheduler.config, algorithm_type="sde-dpmsolver++", use_karras_sigmas=True)
    pipe.enable_model_cpu_offload()
    pipe.vae.enable_tiling()
    return pipe, torch


def contact_sheet(paths, out, title):
    from PIL import Image, ImageDraw, ImageFont
    thumbs = [Image.open(p).convert("RGB").resize((512, 512)) for p in paths]
    cols = min(len(thumbs), 4)
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 512, rows * 512 + 60), (20, 16, 12))
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("arialbd.ttf", 36)
    except OSError:
        font = ImageFont.load_default()
    d.text((16, 10), title, fill=(255, 215, 0), font=font)
    for i, t in enumerate(thumbs):
        x, y = (i % cols) * 512, (i // cols) * 512 + 60
        sheet.paste(t, (x, y))
        d.rectangle([x + 10, y + 10, x + 64, y + 60], fill=(0, 0, 0))
        d.text((x + 24, y + 12), str(i + 1), fill=(255, 215, 0), font=font)
    sheet.save(out, quality=92)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*")
    ap.add_argument("-n", type=int, default=4, help="options per character")
    args = ap.parse_args()

    cfg = json.loads((ROOT / "config" / "characters.json").read_text(encoding="utf-8"))
    names = args.names or list(cfg["characters"])
    outroot = ROOT / "output" / "characters"
    pipe, torch = load_pipe()

    for name in names:
        c = cfg["characters"][name]
        prompt = f"{c['design']}, {c['framing']}, {cfg['style']}"
        d = outroot / name
        d.mkdir(parents=True, exist_ok=True)
        paths = []
        for i in range(args.n):
            p = d / f"option{i + 1}.png"
            if not p.exists():
                t = time.time()
                g = torch.Generator("cpu").manual_seed(zlib.crc32(name.encode()) % 100000 * 10 + i)
                img = pipe(prompt=prompt, negative_prompt=cfg["negative"], num_inference_steps=6,
                           guidance_scale=2.0, width=1024, height=1024, generator=g).images[0]
                img.save(p)
                print(f"{name} option {i + 1} ({time.time() - t:.0f}s)", flush=True)
            paths.append(p)
        contact_sheet(paths, outroot / f"{name}_sheet.jpg", f"{name} - pick 1-{args.n}")
        print(f"sheet: {outroot / f'{name}_sheet.jpg'}", flush=True)


if __name__ == "__main__":
    main()
