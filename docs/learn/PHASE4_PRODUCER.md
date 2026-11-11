# Phase 4 — Producer agent: script → finished vertical Short

Goal: turn a Director run (script + SEO packages) into a ready-to-post 1080×1920 Short on the
8 GB RTX 2070 Super, ₹0, and make it *safe to automate*. Built 2026-11-10.

## What was built
| File | What it is |
|---|---|
| `ai/producer.py` | Producer agent: free GPU → images → voice → motion → subtitles → cover → `post.json` |
| `ai/safety.py` | Image safety gate (Falconsai/nsfw_image_detection, Apache-2.0, CPU, safetensors) |
| `studio/stills.py` | Modesty terms always in the negative prompt; per-shot extra negatives |
| `config/series_bible.json` | Adult deity designs (Shiva, Ganga, Hanuman, Rama, …), name `aliases`, less "cute" style |

```bash
python -m ai.producer output/director/<run>.json   # → output/shorts/<run>/short.mp4, cover.jpg, captions.srt, post.json
```
Every step is cached (stills, wavs, clips), so a re-run only redoes what is missing.

## Concepts
1. **Agent = orchestrator of tools.** The Producer doesn't "think"; it sequences tools (SDXL, Parler-TTS,
   FFmpeg) and checks results. Not every agent needs an LLM.
2. **One big model at a time on 8 GB.** Unload Ollama → load SDXL → unload → load Parler → unload.
3. **Caching / idempotency.** Each artifact is a file; existing files are skipped → cheap retries.
4. **Deterministic character consistency.** Names in prompts ("Mahadeva", "Siva") are replaced *in code*
   with one fixed design per character (`aliases` → `{SHIVA}` → description). No AI guessing.
5. **One main character per shot.** Two characters in one SDXL prompt merged into one body.
6. **Safety gate before publishing.** Generative models can produce unsafe output even with negative
   prompts. Every image is classified; unsafe → new seed (max 4) → else no video.
7. **Code-owned overlays.** Hook text comes from the SEO agent's Hindi `cover_text` (better than a
   translated English hook); a fade-in made the cover text invisible at t=0 → removed for covers.
8. **Human eyes on output.** Reviewing a frame contact sheet found the problems no metric did.

## What went wrong (and the fix)
| Version | Problem | Fix |
|---|---|---|
| v1 | Shiva a different person each shot, often a child; cover text missing | tags + aliases, adult designs, "child" negative, cover without fade |
| v2 | **Shiva + Ganga merged into one topless figure** (3 shots) — deleted, never shared publicly | modesty negatives, 1 character per shot, Ganga as "glowing river" when secondary, NSFW classifier gate |
| v3 | clean; consistent adult Shiva + Bhagiratha; style more "painted epic" than Pixar | — (owner to judge style) |
| Hanuman v1 | Hanuman drawn as a human boy: the source spells "Hanumán", so the alias never matched | strip accents (NFKD) before name matching |
| Hanuman v2 | monkey-faced adult Hanuman with crown + mace in 6/8 shots; shot 1 is an invented "boy looking up" | — (writer could be told: no extra viewer characters) |

Timing on RTX 2070 Super: images ~3–4 min (8 stills), voice ~2.5 min (9 lines), edit < 30 s →
**~7 min per 50 s Short**.

## Known gaps → later phases
- Key actions (Shiva catching Ganga) are hard to show with stills → animation (Phase 7, bigger GPU).
- No background music yet (ACE-Step, Apache-2.0, planned).
- `output/characters/*/chosen.png` + IP-Adapter would lock faces even more (owner picks designs).
- Safety threshold (0.15) not yet tuned on a labelled set — log every score (`safety_log`) and review.
