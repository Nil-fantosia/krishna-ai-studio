"""Visual engine: scene images from a free text-to-image API (Pollinations, no key needed).

Character consistency comes from the series bible: every {CHARACTER} placeholder in a
scene's visual prompt is replaced by the same detailed description, and each scene uses
a fixed seed so re-runs reproduce the same frame.
"""
import re
import time
from pathlib import Path
from urllib.parse import quote

import requests

from .utils import log

API = "https://image.pollinations.ai/prompt/"


def build_prompt(visual: str, bible: dict) -> str:
    chars = bible["characters"]

    def sub(m):
        return chars.get(m.group(1), m.group(0))

    # Scene action goes FIRST so image models don't drop it; style comes last.
    body = re.sub(r"\{([A-Z_]+)\}", sub, visual)
    return f"{body}. {bible['visual_style']}, {bible['negative_style']}"


def generate_image(prompt: str, out: Path, width: int, height: int, seed: int,
                   model: str = "flux", retries: int = 6) -> Path:
    if out.exists() and out.stat().st_size > 10_000:
        log(f"image cached: {out.name}")
        return out
    params = {"width": width, "height": height, "seed": seed, "model": model,
              "nologo": "true", "enhance": "false"}
    wait = 10
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(API + quote(prompt), params=params, timeout=240)
            if r.ok and r.headers.get("content-type", "").startswith("image") and len(r.content) > 10_000:
                out.write_bytes(r.content)
                log(f"image ok: {out.name} ({len(r.content) // 1024} KB)")
                return out
            log(f"image attempt {attempt} failed: HTTP {r.status_code}")
        except requests.RequestException as e:
            log(f"image attempt {attempt} error: {e}")
        time.sleep(wait)
        wait = min(wait * 2, 90)
    raise RuntimeError(f"Image generation failed for {out.name}")
