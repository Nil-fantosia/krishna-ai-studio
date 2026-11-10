"""Hindi translation eval: which local model writes the best Hindi narration?

    python -m ai.eval.hindi_eval --models qwen3:8b qwen3:14b gemma3:12b

Each model translates the 5 test scripts with the *production* prompt (ai.director.translate).
Scores (all computed in plain code — no LLM judges itself):
  * chrF     — character n-gram F-score vs our reference Hindi (0-100). Standard metric for Indian
               languages because it rewards partially-right words (matras, plurals) that BLEU ignores.
  * leak     — % of lines that still contain English words
  * script   — % of lines with characters that are neither Devanagari nor punctuation (e.g. Chinese/Urdu)
  * missing  — lines lost or merged by the model
  * length   — output length / reference length (too long = video runs over time)
  * sec      — seconds per 5-line script (speed on this GPU)
A side-by-side sheet (reference + every model, line by line) is written for a human check: metrics are a
proxy, a native speaker's eye is the final judge.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

from ..director import LocalText, postedit, translate
from ..llm import LLM
from ..mt import MODELS as INDICTRANS
from ..mt import IndicTrans2

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "output" / "eval"
TESTSET = Path(__file__).with_name("hindi_testset.json")
SYSTEM = {"role": "system", "content": "You are the translator of a Hindi YouTube channel that tells Hindu "
          "mythology stories to Indian families. Write in Hindi (Devanagari)."}


# ---------- chrF from scratch (Popović 2015; same definition as sacreBLEU's chrF, beta=2, n=1..6) ----------

def _ngrams(s: str, n: int) -> Counter:
    s = s.replace(" ", "")
    return Counter(s[i:i + n] for i in range(len(s) - n + 1))


def chrf(hyps: list[str], refs: list[str], max_n: int = 6, beta: float = 2.0) -> float:
    """Corpus-level chrF: add up n-gram matches over all lines, then one F-score (recall weighted ×2)."""
    prec, rec = [], []
    for n in range(1, max_n + 1):
        match = hyp_total = ref_total = 0
        for h, r in zip(hyps, refs):
            hn, rn = _ngrams(h, n), _ngrams(r, n)
            match += sum((hn & rn).values())
            hyp_total += sum(hn.values())
            ref_total += sum(rn.values())
        prec.append(match / hyp_total if hyp_total else 0.0)
        rec.append(match / ref_total if ref_total else 0.0)
    p, r = sum(prec) / max_n, sum(rec) / max_n
    if p + r == 0:
        return 0.0
    return 100 * (1 + beta ** 2) * p * r / (beta ** 2 * p + r)


ALLOWED = re.compile(r"[ऀ-ॿ\s0-9.,!?;:'\"()\-–—…।॥]")


def evaluate(model: str, scripts: list[dict]) -> dict:
    """model: an Ollama name, an IndicTrans2 name, or 'indictrans2-1B+qwen3:8b' (MT + LLM post-edit)."""
    mt_name, _, editor_name = model.partition("+")
    engine = IndicTrans2(mt_name) if mt_name in INDICTRANS else LLM(mt_name)
    editor = LLM(editor_name) if editor_name else None
    hyps, refs, per_line, secs, missing = [], [], [], [], 0
    for sc in scripts:
        en = [l[0] for l in sc["lines"]]
        src = LocalText(title="(test)", hook=en[0], narrations=en, lesson=en[-1], hashtags=["#test"])
        t = time.time()
        try:
            if isinstance(engine, IndicTrans2):
                out = engine.translate(en)
            else:
                out = translate(engine, src, "Hindi (Devanagari)", SYSTEM).narrations
            if editor:
                out = postedit(editor, en, out, SYSTEM)
        except Exception as e:  # a model that can't produce valid output loses these lines
            print(f"   {model} failed on {sc['id']}: {e}", flush=True)
            out = []
        secs.append(time.time() - t)
        missing += max(0, len(en) - len(out))
        for i, (e, ref) in enumerate(sc["lines"]):
            h = out[i] if i < len(out) else ""
            hyps.append(h)
            refs.append(ref)
            per_line.append({"script": sc["id"], "en": e, "ref": ref, "hyp": h})
    engine.unload()
    if editor:
        editor.unload()
    n = len(hyps)
    leak = sum(bool(re.search(r"[A-Za-z]{3,}", h)) for h in hyps)
    script = sum(any(not ALLOWED.match(ch) and not ch.isascii() for ch in h) for h in hyps)
    return {"model": model, "chrF": round(chrf(hyps, refs), 1),
            "leak_pct": round(100 * leak / n), "foreign_script_pct": round(100 * script / n),
            "missing": missing,
            "length_ratio": round(sum(map(len, hyps)) / sum(map(len, refs)), 2),
            "sec_per_script": round(sum(secs) / len(secs), 1), "lines": per_line}


def report(results: list[dict]) -> str:
    md = ["# Hindi translation eval", "",
          f"Test set: {TESTSET.name} — {len(results[0]['lines'])} lines in 5 scripts. "
          "chrF: higher is better (vs reference). leak/foreign: lower is better. length ≈ 1.0 is ideal.", "",
          "| Model | chrF | English leak | Foreign script | Missing | Length | Sec/script |",
          "|---|---|---|---|---|---|---|"]
    for r in sorted(results, key=lambda r: -r["chrF"]):
        md.append(f"| `{r['model']}` | **{r['chrF']}** | {r['leak_pct']}% | {r['foreign_script_pct']}% | "
                  f"{r['missing']} | {r['length_ratio']} | {r['sec_per_script']} |")
    md += ["", "## Side by side (for a human check)", ""]
    for i, line in enumerate(results[0]["lines"]):
        md += [f"**{line['script']} {i % 5 + 1}.** {line['en']}  ", f"- ✅ reference: {line['ref']}  "]
        md += [f"- `{r['model']}`: {r['lines'][i]['hyp'] or '— (missing)'}  " for r in results]
        md.append("")
    return "\n".join(md)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["qwen3:8b", "qwen3:14b", "gemma3:12b"])
    args = ap.parse_args()
    scripts = json.loads(TESTSET.read_text(encoding="utf-8"))["scripts"]
    results = []
    for m in args.models:
        print(f"[eval] {m} …", flush=True)
        r = evaluate(m, scripts)
        print(f"   chrF {r['chrF']} | leak {r['leak_pct']}% | foreign {r['foreign_script_pct']}% | "
              f"missing {r['missing']} | length {r['length_ratio']} | {r['sec_per_script']} s/script", flush=True)
        results.append(r)
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    (OUT / f"hindi_{stamp}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    md = OUT / f"hindi_{stamp}.md"
    md.write_text(report(results), encoding="utf-8")
    print(f"[eval] report: {md}")


if __name__ == "__main__":
    main()
