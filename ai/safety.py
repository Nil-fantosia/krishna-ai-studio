"""Image safety gate — every generated image is checked before it can enter a video.

Why: on 2026-11-10 SDXL drew Shiva + Ganga merged into one topless figure. Negative prompts reduce
this but never guarantee it, and an automated channel must not depend on luck. So: a classifier
(Falconsai/nsfw_image_detection, Apache-2.0, ViT, safetensors, CPU) scores each image; above the
threshold the image is regenerated with a new seed; if it keeps failing, the video is not made.
The threshold is strict on purpose (family channel): false alarms only cost a re-roll.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HF_HOME", str(ROOT.parent / ".cache" / "hf"))
MODEL = "Falconsai/nsfw_image_detection"
THRESHOLD = 0.15


class ImageSafety:
    def __init__(self):
        from huggingface_hub import snapshot_download
        from transformers import AutoImageProcessor, AutoModelForImageClassification
        path = snapshot_download(MODEL, allow_patterns=["*.json", "model.safetensors"])  # no pickle files
        self.proc = AutoImageProcessor.from_pretrained(path)
        self.model = AutoModelForImageClassification.from_pretrained(path, use_safetensors=True).eval()
        self.nsfw_idx = {v.lower(): int(k) for k, v in self.model.config.id2label.items()}["nsfw"]

    def nsfw_score(self, image_path: Path) -> float:
        import torch
        from PIL import Image
        img = Image.open(image_path).convert("RGB")
        with torch.no_grad():
            logits = self.model(**self.proc(images=img, return_tensors="pt")).logits
        return float(torch.softmax(logits, -1)[0, self.nsfw_idx])

    def is_safe(self, image_path: Path) -> tuple[bool, float]:
        s = self.nsfw_score(image_path)
        return s < THRESHOLD, s
