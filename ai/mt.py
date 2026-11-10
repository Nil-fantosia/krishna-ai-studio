"""Machine translation with AI4Bharat IndicTrans2 (MIT) — the Hindi engine chosen by the eval.

Eval result (docs/learn/PHASE2B_EVAL.md, 25 narration lines): IndicTrans2-1B chrF 53.4 at 0.7 s/script
vs qwen3:8b 38.1 (47.3 with glossary prompt) at 10 s and qwen3:14b 52.5 at 95 s.
It is a dedicated translation model, not a chat LLM: no prompt, it just translates sentences.
Note: loading it runs AI4Bharat's own model code (trust_remote_code) — reviewed and approved by the
owner on 2026-11-10; weights are loaded only from .safetensors (never the pickle .bin).
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HF_HOME", str(ROOT.parent / ".cache" / "hf"))
os.environ.setdefault("HF_TOKEN_PATH", str(Path.home() / ".cache" / "huggingface" / "token"))

MODELS = {"indictrans2-200M": "ai4bharat/indictrans2-en-indic-dist-200M",
          "indictrans2-1B": "ai4bharat/indictrans2-en-indic-1B"}
LANG = {"hi": "hin_Deva"}


class IndicTrans2:
    def __init__(self, name: str = "indictrans2-1B"):
        import torch
        from IndicTransToolkit.processor import IndicProcessor
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        model_id = MODELS[name]
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(model_id, trust_remote_code=True)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(
            model_id, trust_remote_code=True, use_safetensors=True,
            torch_dtype=torch.float16).to("cuda").eval()
        self.ip = IndicProcessor(inference=True)

    def translate(self, lines: list[str], lang: str = "hi") -> list[str]:
        batch = self.ip.preprocess_batch(lines, src_lang="eng_Latn", tgt_lang=LANG[lang])
        enc = self.tok(batch, truncation=True, padding="longest", return_tensors="pt").to("cuda")
        with self.torch.no_grad():
            gen = self.model.generate(**enc, use_cache=False, min_length=0, max_length=256, num_beams=5)
        with self.tok.as_target_tokenizer():
            out = self.tok.batch_decode(gen.cpu().tolist(), skip_special_tokens=True,
                                        clean_up_tokenization_spaces=True)
        return self.ip.postprocess_batch(out, lang=LANG[lang])

    def unload(self):
        del self.model
        self.torch.cuda.empty_cache()
