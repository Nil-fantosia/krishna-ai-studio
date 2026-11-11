# CLAUDE.md — Krishna AI Studio

AI pipeline for a cinematic **Hindi animated series on Lord Krishna** (YouTube + Shorts/Reels).
Portfolio project for the owner's AI-dev career; later a SaaS. **Budget ₹0** — local open-source models only.

**Read before any work:**
0. [`REPORT.md`](REPORT.md) — short status for whichever PC you are on (office or home)
1. [`HANDOFF.md`](HANDOFF.md) — live status and next steps
2. [`docs/PROJECT_DOCUMENTATION.md`](docs/PROJECT_DOCUMENTATION.md) — full project info, architecture, formats, roadmap, rules

## Quick facts
- Current episodes: `episodes/ep01_screenplay.json` (why Krishna came, 82 shots) and `episodes/ep02_screenplay.json`
  (birth leela, 84 shots), ~10 min each, 3 Insta/FB shorts each (`shorts` key). Plan: `episodes/PLAN_EP01_EP02.md`.
  Style reference: https://www.youtube.com/watch?v=AWUM2hSW6TI (Pixar-like 3D, narrator-led, "3 सीख" ending)
- Engines: `studio/stills.py` (SDXL + IP-Adapter), `studio/animate.py` (Wan 2.2 I2V), `studio/voices.py` (Indic Parler-TTS)
- v1 renderer `run_episode.py` works (still images + edge-tts); v2 renderer `run_episode_v2.py` is TODO
- Venv at `../venv`, models at `../.cache/hf` (set via `HF_HOME` in code), outputs in `output/` (git-ignored)

## Commands
```bash
python tools/gpu_check.py                       # pick hardware profile → .profile
python tools/character_sheets.py                # character design options
python tools/test_shots.py                      # benchmark hero shots 21 57 68
python tools/screenplay_report.py episodes/ep01_screenplay.json
python run_episode.py episodes/ep01_krishna_janm.json   # v1 draft

# AI agents (needs Ollama with qwen3:8b + bge-m3) — learning notes in docs/learn/
python -m ai.rag.ingest --download              # build scripture RAG index into data/ (git-ignored)
python -m ai.rag.store "query"                  # try the hybrid search
python -m ai.trends [--refresh|--rebrief]       # Trend Scout (YouTube Data API key in .env, git-ignored)
python -m ai.director [--topic "..."]           # Director agent → output/director/*.json
python -m ai.seo [run.json]                     # SEO agent: YouTube/Instagram/Facebook packages
python -m ai.producer [run.json]                # Producer: → output/shorts/<run>/short.mp4 (NSFW-checked images)
python -m ai.eval.hindi_eval --models ...       # Hindi translation eval
```
Setup on a new PC: `setup/setup_windows.ps1` or `setup/setup_linux.sh` (see SETUP_GUIDE.md).

## Rules
- Show the plan / script to the owner **before** long renders or generations.
- No paid APIs, no scraped/reverse-engineered APIs. Only commercially-usable licences (no Wav2Lip, no MusicGen weights).
- Scripture-faithful (Bhagavata Purana etc.), respectful depiction of deities; harm to children only off-screen.
- Spoken/on-screen content in Hindi; code, prompts, docs in English. Shot `visual` prompts short (~77 token CLIP limit).
- Hindi subtitles: FFmpeg `ass` filter + font "Nirmala UI" (never Pillow for Devanagari). Final video `yuv420p`.
- Windows: keep paths short. Never commit `output/` (except `output/characters/*/chosen.png`), models or venv.
- At the end of a session update `HANDOFF.md`; commit + push to `origin main` when the owner asks.
- **Before EVERY push, update `REPORT.md`** (status table, decisions, next steps, what is not in git) —
  the owner works on two PCs (office + home) and reads REPORT.md first on whichever PC they open.
- Money: never pay or start a subscription; the owner approves every payment (see REPORT.md "Decisions").
- Owner writes in simple English/Hinglish — reply simply with clear steps.
