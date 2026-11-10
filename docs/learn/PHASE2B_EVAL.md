# Phase 2b — Evaluation: choosing the Hindi engine with data

Goal: Phase 2 made the *facts* right; the *Hindi* was the weak link. Instead of guessing which model
writes better Hindi, build a small eval harness, measure, change one thing, measure again.
Built 2026-11-10.

## What was built
| File | What it is |
|---|---|
| `ai/eval/hindi_testset.json` | 25 English narration lines (5 mini-scripts) + reference Hindi |
| `ai/eval/hindi_eval.py` | Runs any engine on the test set; chrF (from scratch), English-leak, foreign-script, missing lines, length, speed; side-by-side sheet for a human check |
| `config/glossary_hi.json` | Mythology glossary + 3 style examples (from our own Ep1/Ep2, not the test set) |
| `ai/mt.py` | IndicTrans2 wrapper (AI4Bharat, MIT) — the chosen engine |
| `ai/director.py` | `translate()` (LLM), `postedit()` (LLM fixes terms + code guard), `check_english()` |

```bash
python -m ai.eval.hindi_eval --models qwen3:8b qwen3:14b gemma3:12b indictrans2-1B "indictrans2-1B+qwen3:8b"
```
Reports land in `output/eval/hindi_<time>.md` (git-ignored).

## Concepts
1. **An eval harness turns opinions into numbers.** Fixed test set + fixed metrics + same prompt as
   production → every change can be compared fairly.
2. **chrF** — character n-gram F-score vs a reference. Better than BLEU for Hindi because partly-right
   words (wrong matra, plural) still earn credit. It is a *proxy*: always also read the side-by-side.
3. **Cheap code metrics** catch failures a score hides: English words left in, wrong scripts, lost lines,
   length (a long translation breaks video timing), speed.
4. **Prompt engineering, measured.** Glossary + few-shot style examples raised qwen3:8b from 38.1 → 47.3.
5. **Data leakage.** Some glossary words (जटाएँ, लगाम, अचानक) also occur in the test lines, so part of
   that gain is "studying for the exam". Fix for the future: a held-out test set the glossary never sees.
6. **Specialist beats generalist.** IndicTrans2 (a translation model, no prompt, no glossary → no leakage)
   scored best *and* was ~15× faster than qwen3:8b.
7. **Translate, then post-edit.** MT gives fluent grammar but wrong domain words (matted hair →
   "घुंघराले बाल", hoods → "हुड"); an LLM swaps only those using the glossary.
8. **Guardrails in code.** The post-editor once broke a correct word (पृथ्वी → पृथ्व). Now an edited line
   is accepted only if every *new* word is a glossary term; otherwise the MT line is kept.
9. **Fix problems upstream.** Old 1890s English ("thou hast, O bull among men") was translated literally
   → nonsense and wrong genders. Now the writer must use plain modern English, a regex flags archaic
   words, and length is controlled in English with an exact word budget (small models ignore "shorter").
10. **Remote code is a security decision.** IndicTrans2 ships its own Python model code
    (`trust_remote_code`). It was reviewed (no network/subprocess/exec), the owner approved it, and
    weights load only from `.safetensors` (never the pickle `.bin`).

## Results (25 lines; chrF ↑, everything else ↓ or ≈ 1)
| Engine | chrF | English leak | Length | Sec / 5-line script |
|---|---|---|---|---|
| qwen3:8b, plain prompt | 38.1 | 8% | 1.03 | 10 |
| gemma3:12b, plain prompt | 43.2 | 20% | 1.32 | 41 |
| qwen3:14b, plain prompt | 45.3 | 0% | 1.07 | 99 |
| qwen3:8b + glossary/examples | 47.3* | 0% | 1.07 | 11 |
| qwen3:14b + glossary/examples | 52.5* | 0% | 1.04 | 96 |
| IndicTrans2-200M | 52.3 | 0% | 1.03 | 0.9 |
| IndicTrans2-1B | 53.4 | 0% | 1.03 | **0.7** |
| **IndicTrans2-1B + qwen3:8b post-edit + guard** | **54.1*** | 0% | 1.02 | 12 |

\* partly inflated by glossary/test overlap (concept 5).
(qwen3:8b+glossary was 45.6 in its first run and 47.3 in a later one: LLM sampling varies run to run —
another reason to evaluate on more lines and repeat runs.)

**Decision:** `hi_mythology` uses `"translator": "indictrans2-1B+postedit"` (config/channels.json).

## End-to-end check (Director, topic: Shiva holds the falling Ganga)
Source Mahabharata Anushasana Parva 168; length within 40-60 s with no revisions; modern Hindi; Shiva
catching Ganga present (missing on day 1). Remaining small issues: "अपने जटाएँ में" (should be अपनी
जटाओं में), a repeated verb, slightly odd shot order, titles sometimes mistranslated out of context
("Devotion" → "विचलन" in one run). These are for the human review step / a future title-specific prompt.

## Next ideas
- Held-out test set (no glossary overlap) + 3 runs per engine for stable numbers.
- Title/hook: let the LLM write them directly in Hindi (short, creative) instead of MT.
- Voices: `studio/voices.py` passes the tone in Hindi (e.g. "गंभीर") into an English voice description —
  map tones to English before Parler-TTS (Producer phase).
