"""Local GPU visual engine: SDXL + SDXL-Lightning (8-step) on a consumer GPU.

Free, no watermark, no rate limits. Tuned for 6 GB VRAM (RTX 4050 laptop):
fp16 weights, CPU offload of idle sub-models, tiled VAE decode.
Licenses: SDXL base 1.0 and SDXL-Lightning are CreativeML OpenRAIL++-M (commercial use allowed).
"""
import os
from pathlib import Path

from .utils import log

# keep the ~7 GB of model weights off the C: drive
os.environ.setdefault("HF_HOME", str(Path(__file__).resolve().parents[2] / ".cache" / "hf"))
os.environ.setdefault("HF_TOKEN_PATH", str(Path.home() / ".cache" / "huggingface" / "token"))  # token from `hf auth login`

BASE = "stabilityai/stable-diffusion-xl-base-1.0"
LIGHTNING_REPO = "ByteDance/SDXL-Lightning"
LIGHTNING_LORA = "sdxl_lightning_8step_lora.safetensors"

# SDXL-native 16:9 / 9:16 buckets; FFmpeg upscales to 1080p later
SIZES = {"landscape": (1344, 768), "portrait": (768, 1344)}


class LocalImageGenerator:
    def __init__(self):
        import torch
        from diffusers import StableDiffusionXLPipeline, EulerDiscreteScheduler
        from huggingface_hub import hf_hub_download

        if not torch.cuda.is_available():
            raise RuntimeError("CUDA GPU not available — use --images api")
        self.torch = torch
        log("loading SDXL + Lightning (first run downloads ~7 GB)…")
        pipe = StableDiffusionXLPipeline.from_pretrained(BASE, torch_dtype=torch.float16,
                                                         variant="fp16", use_safetensors=True)
        pipe.load_lora_weights(hf_hub_download(LIGHTNING_REPO, LIGHTNING_LORA))
        pipe.fuse_lora()
        pipe.scheduler = EulerDiscreteScheduler.from_config(pipe.scheduler.config,
                                                            timestep_spacing="trailing")
        pipe.enable_model_cpu_offload()
        pipe.vae.enable_tiling()
        self.pipe = pipe
        log("local image model ready")

    def generate(self, prompt: str, out: Path, seed: int, orientation: str = "landscape") -> Path:
        if out.exists() and out.stat().st_size > 10_000:
            log(f"image cached: {out.name}")
            return out
        w, h = SIZES[orientation]
        g = self.torch.Generator("cuda").manual_seed(seed)
        img = self.pipe(prompt=prompt, num_inference_steps=8, guidance_scale=0,
                        width=w, height=h, generator=g).images[0]
        img.save(out, quality=95)
        log(f"image ok (local GPU): {out.name}")
        return out
