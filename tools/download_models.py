"""Download all models for a hardware profile into ../.cache/hf (resumable).

Usage: python tools/download_models.py --profile gpu_24gb [--skip-video]
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HF_HOME", str(ROOT.parent / ".cache" / "hf"))
os.environ.setdefault("HF_TOKEN_PATH", str(Path.home() / ".cache" / "huggingface" / "token"))  # token from `hf auth login`

from huggingface_hub import constants, file_download, snapshot_download  # noqa: E402

# Windows without Developer Mode cannot create symlinks (WinError 1314). huggingface_hub detects
# that per repo folder, but its parallel download threads race the check and crash. Test once up
# front and, if unsupported, force plain file copies everywhere.
if os.name == "nt" and not file_download.are_symlinks_supported(constants.HF_HUB_CACHE):
    file_download.are_symlinks_supported = lambda *a, **k: False

SIZES = {"Lykon/dreamshaper-xl-lightning": "7 GB", "h94/IP-Adapter": "3.5 GB",
         "ai4bharat/indic-parler-tts": "4 GB", "Wan-AI/Wan2.2-TI2V-5B-Diffusers": "~35 GB",
         "Wan-AI/Wan2.2-I2V-A14B-Diffusers": "~125 GB"}


def get(repo, patterns=None):
    print(f"↓ {repo} ({SIZES.get(repo, '?')})", flush=True)
    path = snapshot_download(repo, allow_patterns=patterns)
    print(f"  ✓ {path}", flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--skip-video", action="store_true")
    args = ap.parse_args()
    prof = json.loads((ROOT / "config" / "hardware_profiles.json").read_text(encoding="utf-8"))[args.profile]

    get(prof["image_model"], ["*.json", "*.txt", "*fp16.safetensors"])
    get("h94/IP-Adapter", ["models/image_encoder/config.json", "models/image_encoder/model.safetensors",
                           "sdxl_models/ip-adapter-plus_sdxl_vit-h.safetensors",
                           "sdxl_models/ip-adapter-plus-face_sdxl_vit-h.safetensors"])
    get(prof["voice_model"])
    get("google/flan-t5-large", ["*.json", "*.model", "*.safetensors"])  # Parler description encoder
    # Hindi translation engine (ai/mt.py). Gated: needs `hf auth login`. Safetensors only, never the .bin.
    get("ai4bharat/indictrans2-en-indic-1B", ["*.json", "*.py", "*.safetensors", "model.SRC", "model.TGT", "LICENSE"])
    if prof.get("video_model") and not args.skip_video:
        get(prof["video_model"])
    print("All models ready.")


if __name__ == "__main__":
    main()
