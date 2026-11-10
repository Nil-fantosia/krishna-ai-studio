# Project Handoff — where we are (updated 2026-11-09)

Read this first when starting a new session (Claude Code or human). It replaces the chat history.
Full details (architecture, formats, licences, roadmap, rules): [docs/PROJECT_DOCUMENTATION.md](docs/PROJECT_DOCUMENTATION.md).
GitHub: https://github.com/Nil-fantosia/krishna-ai-studio (private).

## Goal
AI-made **cinematic Hindi animated series on Shri Krishna** for YouTube (+ Shorts/Reels on
Instagram/Facebook), built as a portfolio project for an AI-dev career. India first, ₹0 budget:
only free, open-source, commercially-licensed models running locally.

## Quality bar
Reference video: https://www.youtube.com/watch?v=E4QhenSrFTQ (Hidden Sanatan, Govardhan Leela,
17.5 min, 885K views). What makes it work: real image-to-video motion, consistent Pixar-like
3D characters, dialogue-driven screenplay with emotion, 3–6 s shots, rain/light effects,
music + SFX. Our v1 (Ken Burns over stills, single narrator) was rejected as not good enough.

## Approved plan (v2)
1. **Screenplay** — DONE: `episodes/ep01_screenplay.json` (102 shots, 75 dialogue lines,
   14 voices, ~8–10 min, Bhagavata Purana 10.1–10.5). Readable: `episodes/SCREENPLAY_EP01.md`
   (regenerate with `python tools/screenplay_report.py episodes/ep01_screenplay.json`).
2. **Character lock** — IN PROGRESS: `tools/character_sheets.py` makes 4 design options each for
   BABY_KRISHNA, KANSA, VASUDEVA, DEVAKI (DreamShaper XL Lightning). **User must pick one per
   character** → save as `output/characters/<NAME>/chosen.png` (these are committed to git).
3. **Animation** — CODE WRITTEN, NOT YET TESTED: `studio/animate.py` (Wan 2.2 I2V via diffusers).
   Needs a 12 GB+ GPU; user will test on a powerful company PC with `tools/test_shots.py`.
4. **Voices** — CODE WRITTEN, NOT YET TESTED: `studio/voices.py` (AI4Bharat Indic Parler-TTS,
   per-character descriptions in `config/voices.json`).
5. **Finish** — TODO: full v2 episode renderer (stills → animate → voices → music/SFX →
   effects/grade → subtitles), music via ACE-Step (Apache 2.0), RIFE interpolation, Real-ESRGAN.

## Next steps
- [ ] `ai4bharat/indic-parler-tts` is a **gated** Hugging Face model: owner accepts its terms on
      huggingface.co, runs `..\venv\Scripts\hf.exe auth login` (read token), then
      `..\venv\Scripts\python.exe tools\download_models.py --profile laptop_6gb` (skips what's done)
- [ ] User picks character designs (sheets in `output/characters/*_sheet.jpg`)
- [ ] On the big PC: `setup/setup_windows.ps1` → `tools/test_shots.py` → review clips vs reference
- [ ] Fix whatever the benchmark shows, then write `run_episode_v2.py` (full renderer)
- [ ] Phase 2: YouTube Data API / Instagram Graph API publishing + review dashboard
- [ ] Phase 3: analytics loop → multi-creator SaaS

## Machines
- Laptop: RTX 4050 6 GB, 16 GB RAM, project at `D:\krishna-ai\krishna-ai-studio`,
  venv at `D:\krishna-ai\venv`, models at `D:\krishna-ai\.cache\hf` (C: drive is nearly full).
- Desktop (set up 2026-11-10): RTX 2070 Super 8 GB, 32 GB RAM, 2.4 TB free on D:.
  Project at `D:\Nil-main\youtube-AI\krishna-ai-studio`, venv (Python 3.12.10) at `..\venv`,
  models at `..\.cache\hf`. Profile `laptop_6gb` (stills + voices, no Wan video model).
  Default `python` here is 3.14 — always use `..\venv\Scripts\python.exe`.
  No symlink privilege → `download_models.py` now falls back to file copies (was crashing, WinError 1314).
- Company PC: details unknown yet — run `tools/gpu_check.py`.

## Decisions & constraints
- Language: Hindi first. Budget: ₹0 → no paid APIs; no scraped/reverse-engineered "free API" tools.
- Only commercially-usable licences (SDXL/DreamShaper OpenRAIL++, Wan Apache 2.0, Parler Apache 2.0).
  Avoid Wav2Lip, MusicGen weights (non-commercial).
- Content: faithful to scripture, respectful depiction, cite sources in every description;
  human review before publishing (YouTube demonetizes mass-produced content).
- Windows MAX_PATH: keep project in a short path.
- v1 pipeline (`run_episode.py`, edge-tts + Ken Burns) still works for quick drafts.
