# CLAUDE.md — Krishna AI Studio

AI pipeline for a cinematic **Hindi animated series on Lord Krishna** (YouTube + Shorts/Reels).
Portfolio project for the owner's AI-dev career; later a SaaS. **Budget ₹0** — local open-source models only.

**Read before any work:**
1. [`HANDOFF.md`](HANDOFF.md) — live status and next steps
2. [`docs/PROJECT_DOCUMENTATION.md`](docs/PROJECT_DOCUMENTATION.md) — full project info, architecture, formats, roadmap, rules

## Quick facts
- Current episode: `episodes/ep01_screenplay.json` (screenplay-v2, 102 shots). Quality bar: https://www.youtube.com/watch?v=E4QhenSrFTQ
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
- Owner writes in simple English/Hinglish — reply simply with clear steps.
