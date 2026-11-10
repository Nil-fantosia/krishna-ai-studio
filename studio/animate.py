"""Animation engine: image-to-video with Wan 2.2 (open source, Apache 2.0) via diffusers.

Turns a shot still into a 3-5 s moving clip: characters move, cloth and hair sway,
water flows, camera moves. Model size is picked by hardware profile:
  gpu_8gb      → Wan2.2-TI2V-5B   (offload="group": weights stream from RAM block by block)
  gpu_12_16gb  → Wan2.2-TI2V-5B   (720p, 24 fps)
  gpu_24gb+    → Wan2.2-I2V-A14B  (480p on 24 GB, 720p on 48 GB+)
"""
import os
from pathlib import Path

from .utils import log

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HF_HOME", str(ROOT.parent / ".cache" / "hf"))
os.environ.setdefault("HF_TOKEN_PATH", str(Path.home() / ".cache" / "huggingface" / "token"))  # token from `hf auth login`

NEG = ("blurry, low quality, worst quality, jpeg artifacts, static, still image, frozen, "
       "deformed, distorted face, extra fingers, bad hands, extra limbs, morphing, flicker, "
       "text, watermark, subtitles, logo")

CAMERA = {
    "push_in": "the camera slowly pushes in", "slow_zoom": "slow gentle zoom in",
    "static": "static camera", "tracking": "the camera tracks smoothly alongside",
    "handheld": "dynamic handheld camera", "pan_left": "the camera pans left",
    "pan_right": "the camera pans right", "tilt_up": "the camera tilts up",
    "tilt_down": "the camera tilts down", "crane_up": "the camera cranes up",
    "crane_down": "the camera cranes down", "drone_forward": "aerial drone shot flying forward",
}


def motion_prompt(shot: dict, bible: dict) -> str:
    import re
    chars = bible["characters"]
    body = re.sub(r"\{([A-Z_]+)\}", lambda m: chars.get(m.group(1), m.group(1).lower()), shot["visual"])
    talking = " The character speaks with natural lip and facial movement." if shot.get("lines") and \
        shot["lines"][0][0] not in ("NARRATOR", "AKASHVANI") else ""
    return (f"{body}. {CAMERA.get(shot.get('move'), '')}. Smooth cinematic motion, "
            f"stylized 3D animated film, expressive acting, volumetric light.{talking}")


class Animator:
    def __init__(self, model_id: str, video_cfg: dict, offload: str = "model"):
        import torch
        from diffusers import WanImageToVideoPipeline, AutoencoderKLWan

        self.torch, self.cfg = torch, video_cfg
        log(f"loading {model_id} (first run downloads the model)…")
        vae = AutoencoderKLWan.from_pretrained(model_id, subfolder="vae", torch_dtype=torch.float32)
        pipe = WanImageToVideoPipeline.from_pretrained(model_id, vae=vae, torch_dtype=torch.bfloat16)
        if torch.cuda.get_device_capability()[0] < 8:
            # Turing (RTX 20xx, T4) has no fast bf16. The UMT5 text encoder overflows in fp16,
            # so only the transformer switches; the pipeline casts embeddings to its dtype.
            pipe.transformer.to(torch.float16)
        if offload == "none":
            pipe.to("cuda")
        elif offload == "group":
            # 8 GB cards: the 5B transformer (~10 GB) can't fit, so stream it block by block
            from diffusers.hooks import apply_group_offloading
            cuda = torch.device("cuda")
            # low_cpu_mem_usage: pin each block on the fly — pinning all ~10 GB up front fails on Windows
            pipe.transformer.enable_group_offload(cuda, offload_type="block_level", num_blocks_per_group=1,
                                                  use_stream=True, low_cpu_mem_usage=True)
            apply_group_offloading(pipe.text_encoder, cuda, offload_type="leaf_level")
            pipe.vae.to(cuda)  # no enable_tiling(): broken for the Wan 2.2 VAE (patchified input) in diffusers 0.35
        else:
            pipe.enable_model_cpu_offload()
        self.pipe = pipe
        log("animator ready")

    def _fit(self, image):
        import math
        area = self.cfg["max_area"]
        mod = self.pipe.vae_scale_factor_spatial * self.pipe.transformer.config.patch_size[1]
        aspect = image.height / image.width
        h = round(math.sqrt(area * aspect)) // mod * mod
        w = round(math.sqrt(area / aspect)) // mod * mod
        return image.resize((w, h)), w, h

    def animate(self, still: Path, prompt: str, out: Path, seed: int = 0) -> Path:
        from diffusers.utils import export_to_video, load_image
        if out.exists():
            log(f"clip cached: {out.name}")
            return out
        image, w, h = self._fit(load_image(str(still)))
        g = self.torch.Generator("cpu").manual_seed(seed)
        frames = self.pipe(image=image, prompt=prompt, negative_prompt=NEG, height=h, width=w,
                           num_frames=self.cfg["num_frames"], guidance_scale=self.cfg["guidance"],
                           num_inference_steps=self.cfg["steps"], generator=g).frames[0]
        export_to_video(frames, str(out), fps=self.cfg["fps"])
        log(f"animated: {out.name} ({w}x{h}, {len(frames)} frames)")
        return out
