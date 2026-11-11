"""Shot stills: one key image per screenplay shot, with character identity locked by IP-Adapter.

Character identity comes from output/characters/<NAME>/chosen.png (picked from the
reference sheets). The first character tag in a shot's visual is used as the reference.
"""
import json
import os
import re
from pathlib import Path

from .utils import log

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HF_HOME", str(ROOT.parent / ".cache" / "hf"))
os.environ.setdefault("HF_TOKEN_PATH", str(Path.home() / ".cache" / "huggingface" / "token"))  # token from `hf auth login`

NEG = ("nude, naked, nsfw, topless, nipples, cleavage, revealing clothes, lingerie, sexy, "  # always: family channel
       "text, watermark, logo, blurry, lowres, deformed, extra limbs, extra fingers, bad hands, "
       "duplicate faces, merged bodies, ugly, photo, realistic")
FRAMING = {"WIDE": "wide establishing shot", "AERIAL": "aerial view", "MEDIUM": "medium shot",
           "CLOSE": "close-up shot", "ECU": "extreme close-up", "LOW": "low angle shot",
           "HIGH": "high angle shot", "OTS": "over-the-shoulder shot", "TWO-SHOT": "two-shot",
           "TRACKING": "dynamic wide shot", "TOP": "top-down shot", "TITLE": "", "END": ""}


class StillGenerator:
    def __init__(self, model: str, image_cfg: dict):
        import torch
        from diffusers import StableDiffusionXLPipeline, DPMSolverMultistepScheduler

        self.torch, self.cfg = torch, image_cfg
        pipe = StableDiffusionXLPipeline.from_pretrained(model, torch_dtype=torch.float16, variant="fp16")
        pipe.scheduler = DPMSolverMultistepScheduler.from_config(
            pipe.scheduler.config, algorithm_type="sde-dpmsolver++", use_karras_sigmas=True)
        pipe.load_ip_adapter("h94/IP-Adapter", subfolder="sdxl_models",
                             weight_name="ip-adapter-plus_sdxl_vit-h.safetensors",
                             image_encoder_folder="models/image_encoder")
        pipe.enable_model_cpu_offload()
        pipe.vae.enable_tiling()
        self.pipe = pipe
        self.bible = json.loads((ROOT / "config" / "series_bible.json").read_text(encoding="utf-8"))

    def reference(self, visual: str):
        from PIL import Image
        for tag in re.findall(r"\{([A-Z_]+)\}", visual):
            p = ROOT / "output" / "characters" / tag / "chosen.png"
            if p.exists():
                return Image.open(p).convert("RGB")
        return None

    def prompt(self, shot: dict) -> str:
        chars = self.bible["characters"]
        body = re.sub(r"\{([A-Z_]+)\}", lambda m: chars.get(m.group(1), m.group(1).lower()), shot["visual"])
        framing = FRAMING.get(shot["shot"], "")
        return f"{framing + ', ' if framing else ''}{body}. {self.bible['visual_style']}"

    def generate(self, shot: dict, out: Path, seed: int, ip_scale: float = 0.55, extra_neg: str = "") -> Path:
        if out.exists():
            log(f"still cached: {out.name}")
            return out
        ref = self.reference(shot["visual"])
        self.pipe.set_ip_adapter_scale(ip_scale if ref is not None else 0.0)
        if ref is None:  # IP-Adapter still needs an image input; a blank one has no effect at scale 0
            from PIL import Image
            ref = Image.new("RGB", (224, 224), (128, 128, 128))
        g = self.torch.Generator("cpu").manual_seed(seed)
        img = self.pipe(prompt=self.prompt(shot), negative_prompt=NEG + (", " + extra_neg if extra_neg else ""),
                        ip_adapter_image=ref,
                        num_inference_steps=self.cfg["steps"], guidance_scale=self.cfg["guidance"],
                        width=self.cfg["width"], height=self.cfg["height"], generator=g).images[0]
        img.save(out)
        log(f"still ok: {out.name}")
        return out
