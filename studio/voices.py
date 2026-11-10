"""Character voices: emotional Hindi speech per character with AI4Bharat Indic Parler-TTS
(open source, Apache 2.0). Divine voices get an FFmpeg reverb/echo.
"""
import json
import os
from pathlib import Path

from .utils import log, run_ffmpeg

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HF_HOME", str(ROOT.parent / ".cache" / "hf"))
os.environ.setdefault("HF_TOKEN_PATH", str(Path.home() / ".cache" / "huggingface" / "token"))  # token from `hf auth login`
MODEL = "ai4bharat/indic-parler-tts"


class VoiceStudio:
    def __init__(self, device: str = "cuda"):
        import torch
        from parler_tts import ParlerTTSForConditionalGeneration
        from transformers import AutoTokenizer

        self.torch, self.device = torch, device
        self.model = ParlerTTSForConditionalGeneration.from_pretrained(MODEL).to(device)
        self.tok = AutoTokenizer.from_pretrained(MODEL)
        self.desc_tok = AutoTokenizer.from_pretrained(self.model.config.text_encoder._name_or_path)
        self.cfg = json.loads((ROOT / "config" / "voices.json").read_text(encoding="utf-8"))

    def speak(self, who: str, tone: str, text: str, out: Path, seed: int = 42) -> Path:
        import soundfile as sf
        if out.exists():
            return out
        desc = f"{self.cfg['voices'].get(who, self.cfg['voices']['NARRATOR'])} The tone is {tone}. {self.cfg['quality']}"
        d = self.desc_tok(desc, return_tensors="pt").to(self.device)
        p = self.tok(text, return_tensors="pt").to(self.device)
        self.torch.manual_seed(seed)
        audio = self.model.generate(input_ids=d.input_ids, attention_mask=d.attention_mask,
                                    prompt_input_ids=p.input_ids, prompt_attention_mask=p.attention_mask)
        raw = out.with_suffix(".raw.wav")
        sf.write(raw, audio.cpu().numpy().squeeze(), self.model.config.sampling_rate)
        af = "loudnorm=I=-16:TP=-1.5"
        if who in self.cfg["reverb"]:
            af = "aecho=0.8:0.85:60|120:0.35|0.2," + af
        run_ffmpeg(["-i", raw, "-af", af, "-ar", "44100", out])
        raw.unlink()
        log(f"voice ok: {out.name} ({who}, {tone})")
        return out
