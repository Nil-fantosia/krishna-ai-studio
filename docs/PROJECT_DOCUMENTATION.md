# Krishna AI Studio — Complete Project Documentation

> **For Claude / any AI assistant:** this document is the single source of truth for the project.
> Read it fully before doing anything. Also read [`HANDOFF.md`](../HANDOFF.md) for the latest status.
> Owner: Nil (GitHub: [Nil-fantosia](https://github.com/Nil-fantosia)) · Repo: `Nil-fantosia/krishna-ai-studio`
> Last updated: 2026-11-09

---

## 1. Project in one paragraph

An **AI production pipeline** that creates a **cinematic Hindi animated series about Lord Krishna**
(Hindu mythology) and publishes it to **YouTube**, with vertical **Shorts/Reels** for Instagram and
Facebook. The owner is building a career in AI development: the pipeline is the **portfolio
project** (GitHub + LinkedIn), the channel is the **proof it works**, and the long-term product is a
**SaaS** that lets other creators turn stories into published animated series. Budget is **₹0**:
only free, open-source, commercially-licensed models running on local NVIDIA GPUs.

## 2. Goals

| Goal | Detail |
|---|---|
| Career | Showcase end-to-end AI engineering (LLM writing, diffusion, video generation, TTS, media pipeline, APIs) on GitHub + LinkedIn |
| Content | Sequential series "श्री कृष्ण लीला" — Ep 1 Krishna Janm, Ep 2 Putana, then Bal Leela, Govardhan, etc. |
| Audience | India first (Hindi), expand later (English/regional dubs) |
| Revenue | YouTube Partner Program ads (main), Shorts; brand deals later. Meta pays little in India — use it for reach |
| Product | Phase 3: multi-creator SaaS built on this pipeline |

### Business realities (keep in mind)
- **YouTube monetization:** 1,000 subscribers + 4,000 watch hours (12 months) or 10M Shorts views (90 days).
- **YouTube "inauthentic content" policy:** mass-produced, repetitive, low-effort AI videos get demonetized.
  Each episode must be an original, well-crafted story with human review. **Never** auto-publish without review.
- **No fake engagement** (bought views/bots) — gets channels banned.
- **Religious sensitivity:** stay faithful to scripture (Bhagavata Purana, Mahabharata, Harivamsha),
  depict deities respectfully, cite sources in every description.
- Disclose AI use in descriptions; mark "altered or synthetic content" in YouTube Studio when realistic.

## 3. Quality bar (very important)

**Reference video:** <https://www.youtube.com/watch?v=E4QhenSrFTQ> — *"When Shri Krishna Lifts Govardhan
Parvat"* by Hidden Sanatan: 17.5 min, 885K views in 2 months on a 2.7K-subscriber channel.

What makes it work — every episode must match these:
1. **Real animation** (image-to-video): characters gesture, talk, react; camera moves.
2. **Consistent characters**: the same Pixar-like 3D baby Krishna (blue skin, crown, peacock feather) in every shot.
3. **Screenplay with dialogue** between characters, emotion and a moral resolution — not just narration.
4. **Short shots (3–6 s)** with variety: wide, medium, close-up, reaction shots.
5. **Atmosphere**: rain, lightning, god rays, crowds, warm colour grade.
6. **Music score + sound effects** under every scene.
7. **Length** 10–18 min (more ad revenue).

The owner **rejected v1** (Ken Burns zoom over still images + one narrator) as not good enough.

## 4. Current status (2026-11-09)

| Part | Status |
|---|---|
| v1 pipeline (stills + edge-tts + Ken Burns + Shorts + SEO) | ✅ Working, tested: 4:26 1080p episode + 3 Shorts + thumbnail + metadata |
| Ep 1 + Ep 2 screenplays (82 + 84 shots, ~10 min each, 3 shorts each) | ✅ Done — `episodes/ep01_screenplay.json`, `ep02_screenplay.json` |
| Character design sheets (4 chars × 4 options) | 🔄 Generating on laptop; **owner must pick one per character** |
| Shot stills with identity lock (SDXL + IP-Adapter) | 📝 Code written, not tested |
| Animation (Wan 2.2 image-to-video) | 📝 Code written, not tested — needs 12 GB+ GPU |
| Character voices (Indic Parler-TTS) | 📝 Code written, not tested |
| Full v2 episode renderer (`run_episode_v2.py`) | ❌ TODO |
| Music (ACE-Step), SFX, effects, colour grade | ❌ TODO |
| Auto-publish (YouTube / Instagram / Facebook APIs) | ❌ TODO (Phase 2) |
| Analytics loop + SaaS | ❌ TODO (Phase 3) |

## 5. Architecture

```
                 ┌──────────────── config/ ─────────────────┐
                 │ series_bible · characters · voices ·      │
                 │ hardware_profiles                         │
                 └───────────────────────────────────────────┘
episodes/ep01_screenplay.json  (acts → shots: framing, camera, visual, dialogue, sfx, music)
        │
        ├─► tools/character_sheets.py ─► output/characters/<NAME>/chosen.png  (identity refs)
        │
        ├─► studio/stills.py    SDXL (DreamShaper XL Lightning) + IP-Adapter → 1 key image / shot
        ├─► studio/animate.py   Wan 2.2 image-to-video → 3–5 s clip / shot
        ├─► studio/voices.py    Indic Parler-TTS → one emotional voice per character (+reverb for gods)
        │
        └─► [TODO] run_episode_v2.py: clips + dialogue + music + SFX + effects + grade + subtitles
                     → episode.mp4 · Shorts · thumbnail · .srt · youtube_metadata.json
                     → [Phase 2] review dashboard → YouTube / Instagram / Facebook APIs
                     → [Phase 3] YouTube Analytics → feedback into next episode
```

## 6. Repository map

```
krishna-ai-studio/
├── CLAUDE.md                 auto-loaded instructions for Claude Code
├── HANDOFF.md                short live status + next steps (update every session)
├── SETUP_GUIDE.md            install & run on any NVIDIA PC
├── README.md                 public overview (GitHub/LinkedIn)
├── docs/PROJECT_DOCUMENTATION.md   ← this file
├── requirements.txt
├── run_episode.py            v1 renderer (works)
├── config/
│   ├── series_bible.json     series title, short character tags, visual style, edge-tts voice, brand/SEO
│   ├── characters.json       long character designs for reference sheets
│   ├── voices.json           Indic Parler-TTS speaker + description per character
│   └── hardware_profiles.json  model/settings per GPU class
├── episodes/
│   ├── ep01_krishna_janm.json  v1 script (12 scenes, narration only)
│   ├── ep01_screenplay.json    Ep1 "भगवान क्यों आए?" (82 shots)  ← current
│   ├── ep02_screenplay.json    Ep2 "श्री कृष्ण जन्म लीला" (84 shots)
│   ├── SCREENPLAY_EP0N.md      readable versions (generated)
│   └── archive/                old 102-shot combined draft
├── studio/
│   ├── stills.py  animate.py  voices.py        v2 engines
│   ├── images.py  local_images.py  voice.py     v1 image/TTS
│   ├── assemble.py  subtitles.py  shorts.py  seo.py  utils.py   shared FFmpeg/SEO
├── tools/
│   ├── gpu_check.py          detect GPU/RAM/disk → writes .profile
│   ├── download_models.py    download models for a profile
│   ├── character_sheets.py   design options per character
│   ├── test_shots.py         benchmark hero shots end-to-end
│   └── screenplay_report.py  JSON → readable Markdown + runtime estimate
└── setup/
    ├── setup_windows.ps1     one-command setup (Windows)
    └── setup_linux.sh        one-command setup (Linux)
```
Not in git: `output/` (except `output/characters/*/chosen.png`), `../venv`, `../.cache/hf` (models).

## 7. Tech stack & licences

| Purpose | Tool / model | Licence | Commercial OK |
|---|---|---|---|
| Language | Python 3.11+ (tested 3.14) | — | — |
| Video/audio processing | FFmpeg (bundled via `imageio-ffmpeg`; zoompan, libass) | LGPL/GPL | ✅ |
| Images | `Lykon/dreamshaper-xl-lightning` (SDXL) | CreativeML OpenRAIL++-M | ✅ |
| Character identity | `h94/IP-Adapter` (ip-adapter-plus_sdxl_vit-h) | Apache 2.0 | ✅ |
| Animation | `Wan-AI/Wan2.2-TI2V-5B` / `Wan2.2-I2V-A14B` (diffusers) | Apache 2.0 | ✅ |
| Hindi voices (v2) | `ai4bharat/indic-parler-tts` | Apache 2.0 | ✅ |
| Hindi voice (v1) | edge-tts (`hi-IN-MadhurNeural`) | free online service | ⚠ drafts only |
| Planned: music | ACE-Step | Apache 2.0 | ✅ |
| Planned: smoothness / upscale | Practical-RIFE / Real-ESRGAN | MIT / BSD | ✅ |
| Planned: lip-sync | bytedance/LatentSync | Apache 2.0 | ✅ |
| Low-VRAM alternative | deepbeepmeep/Wan2GP, lllyasviel/FramePack | check before use | — |
| **Do NOT use** | Wav2Lip, MusicGen weights (non-commercial); scraped / reverse-engineered "free API" tools (ToS violation) | | ❌ |

## 8. Hardware profiles

`tools/gpu_check.py` picks one and saves it in `.profile`. Defined in `config/hardware_profiles.json`.

| Profile | GPU / RAM | Images | Animation |
|---|---|---|---|
| `laptop_6gb` | 6–8 GB / 16 GB | DreamShaper XL | none — camera motion + effects (owner's laptop: RTX 4050) |
| `gpu_12_16gb` | 12–16 GB / 32 GB | DreamShaper XL | Wan 2.2 TI2V-5B, 720p, 24 fps, 121 frames |
| `gpu_24gb` | 24 GB / 64 GB | DreamShaper XL | Wan 2.2 I2V-A14B, 480p, 16 fps, 81 frames |
| `gpu_48gb_plus` | 40 GB+ / 64 GB | DreamShaper XL | Wan 2.2 I2V-A14B, 720p, no offload |

Model downloads: DreamShaper ~7 GB, IP-Adapter ~3.5 GB, Parler ~4 GB, Wan 5B ~35 GB, Wan A14B ~125 GB.

## 9. Setup (any NVIDIA PC)

Requirements: Python 3.11+, Git, latest NVIDIA driver. Keep the project in a **short path**
(e.g. `D:\krishna-ai\`) — Windows 260-char path limit broke a run once.

```bash
mkdir krishna-ai && cd krishna-ai
git clone https://github.com/Nil-fantosia/krishna-ai-studio.git
cd krishna-ai-studio
```
```powershell
# Windows
powershell -ExecutionPolicy Bypass -File setup\setup_windows.ps1        # add -SkipVideoModel for a first try
```
```bash
# Linux
bash setup/setup_linux.sh            # add --skip-video for a first try
```
The script: checks GPU → creates `../venv` → installs PyTorch (CUDA 12.8) + `requirements.txt` →
runs `gpu_check.py` → downloads models to `../.cache/hf`.

Activate the venv afterwards: `..\venv\Scripts\activate` (Windows) / `source ../venv/bin/activate` (Linux).

## 10. How to run each step

| Step | Command | Output |
|---|---|---|
| Hardware check | `python tools/gpu_check.py` | recommended profile → `.profile` |
| Readable screenplay | `python tools/screenplay_report.py episodes/ep01_screenplay.json` | `episodes/SCREENPLAY_EP01.md` |
| Character designs | `python tools/character_sheets.py` (or `KANSA DEVAKI -n 6`) | `output/characters/<NAME>_sheet.jpg` |
| Pick designs | copy best `output/characters/<NAME>/optionN.png` → `chosen.png`, commit it | identity refs |
| Hero-shot benchmark | `python tools/test_shots.py` (`--shots 21 57 68`, `--profile`, `--skip-video`) | `output/benchmark/<profile>/` + `report.json` |
| v1 draft episode | `python run_episode.py episodes/ep01_krishna_janm.json --images local` | `output/ep01_krishna_janm/` |

## 11. Screenplay format (`screenplay-v2`)

```json
{
  "format": "screenplay-v2", "episode": 1, "slug": "ep01_krishna_janm",
  "title": "...", "title_short": "...", "source": "Bhagavata Purana ...", "target_minutes": 10,
  "cast": { "KANSA": {"name": "कंस", "voice": "deep, harsh, arrogant male"}, ... },
  "acts": [ { "title": "विवाह और आकाशवाणी", "shots": [
    { "n": 21, "shot": "ECU", "move": "push_in", "anim": "full",
      "visual": "extreme close-up of {KANSA} eyes widening in shock, divine light reflected in them",
      "lines": [["AKASHVANI", "गूँजती", "उसी की आठवीं संतान... तेरा काल बनेगी!"]],
      "sfx": "thunder", "music": "dark hit", "overlay": "(optional on-screen text)" } ] } ]
}
```
- `shot`: WIDE · AERIAL · MEDIUM · CLOSE · ECU · LOW · HIGH · OTS · TWO-SHOT · TRACKING · TOP · TITLE · END
- `move`: push_in · slow_zoom · static · tracking · handheld · pan_left/right · tilt_up/down · crane_up/down · drone_forward
- `anim`: `full` = image-to-video; `motion` = camera move only
- `visual`: **English**, keep short (SDXL reads ~77 tokens); `{TAG}` → short tag from `series_bible.json`
- `lines`: `[speaker, tone (Hindi), text (Hindi)]`; speaker must exist in `cast` and `config/voices.json`
- Shot length ≈ dialogue length; silent shots ≈ 3 s. Aim 100–180 shots for 10–18 min.

### Episode 1 structure (श्री कृष्ण जन्म, Bhagavata 10.1–10.5)
1. Cold open — Vasudeva in the stormy Yamuna (hook) → title
2. Mathura & Kansa → Devaki's wedding → Akashvani → Vasudeva's promise
3. First child returned → Narada's doubt → prison, Ugrasena jailed → six children (off-screen, respectful) → Yogmaya moves 7th (Balarama) → divine glow of 8th → devas pray
4. Ashtami midnight → Vishnu appears (4 arms) → becomes baby
5. Chains break → Yamuna crossing, Sheshnag, Yamuna parts → Gokul swap → return
6. Yogmaya rises from Kansa's hands — "your killer is born elsewhere"
7. Nand Utsav in Gokul → Kansa orders infants killed → Putana teaser (Ep 2 hook) → CTA

## 12. Configuration reference

- **`series_bible.json`** — `characters` = **short** tags injected into shot prompts (keep ≤ 15 words);
  `visual_style` (short, appended to every prompt); `voice` (edge-tts, v1); `brand` (CTA, hashtags, tags); `video` (1920×1080, 30 fps).
- **`characters.json`** — long `design` + `framing` used only for reference sheets; global `style`, `negative`.
- **`voices.json`** — per character: Parler speaker name (Rohit, Divya, Aman, Rani) + plain-English description; `reverb` list for divine voices.
- **`hardware_profiles.json`** — `image` (w, h, steps, guidance), `video` (max_area, num_frames, fps, steps, guidance), `offload` (`model` | `none`).

## 13. Roadmap / task list

**Next (Phase 1 — make Episode 1 great)**
- [ ] Owner picks character designs → commit `chosen.png` files
- [ ] Run `test_shots.py` on the big company PC; compare with the reference video; tune profiles/prompts
- [ ] Test `voices.py` (Indic Parler-TTS) — check Hindi pronunciation & emotion per character
- [ ] Add reference sheets for secondary characters (Vishnu, Yogmaya, Yashoda, Nanda, Narada, Ugrasena, Sheshnag, Putana)
- [ ] Write `run_episode_v2.py`: stills → animate → voices → timeline (shot length = dialogue) →
      music (ACE-Step) + SFX → effects (rain, light rays, particles) → colour grade + grain →
      subtitles → Shorts → thumbnail → SEO (reuse `assemble.py`, `subtitles.py`, `shorts.py`, `seo.py`)
- [ ] RIFE interpolation + Real-ESRGAN upscale; optional LatentSync lip-sync for dialogue close-ups
- [ ] Laptop fallback: shots with `anim: full` but no video model → motion + effects

**Phase 2 — publish**
- [ ] Review dashboard (approve/reject shots and final video)
- [ ] YouTube Data API v3 upload (title, description, chapters, tags, captions .srt, thumbnail, scheduling)
- [ ] Instagram Graph API + Facebook Pages API for Reels
- [ ] LLM script writer (free tier / local) producing `screenplay-v2` from an outline

**Phase 3 — grow & SaaS**
- [ ] YouTube Analytics API → retention/CTR insights → feed into next screenplay & thumbnails
- [ ] Multi-user web app (story → series), job queue for GPU rendering
- [ ] LinkedIn case study with real numbers; make repo public

## 14. Known issues & lessons learned
- Free web image API (Pollinations): low resolution + watermark + ignores long prompts → replaced by local SDXL.
- Long character descriptions crowd out the scene → keep shot prompts short, put identity in IP-Adapter refs.
- Burned-in Hindi subtitles need libass (FFmpeg `ass` filter) + font **Nirmala UI** for correct matras; Pillow breaks Devanagari.
- Final video must be `yuv420p` (fixed in `assemble.finalize`).
- `edge-tts` has only 2 Hindi voices → v2 uses Indic Parler-TTS.
- Owner's laptop C: drive is nearly full → everything lives on `D:\krishna-ai`.
- `gh auth login --web` waits for Enter when run non-interactively — pipe `echo` into it.

## 15. Rules for Claude when working on this project
1. Start every session by reading `HANDOFF.md` and this document; finish by updating `HANDOFF.md`.
2. Show plans/scripts to the owner **before** long generations ("don't generate, show me first" was requested).
3. ₹0 budget: no paid APIs unless the owner explicitly changes this. No scraped/reverse-engineered APIs.
4. Only commercially-usable licences (section 7). Check the licence before adding any model/tool.
5. Scripture-faithful, respectful content; violence toward children only off-screen; cite sources.
6. Hindi for all on-screen/spoken content; English for code, prompts and docs.
7. Keep paths short on Windows; models in `../.cache/hf`; never commit `output/`, models or venv.
8. Commit with clear messages and push to `origin main` when the owner asks.
9. Owner communicates in Hinglish/simple English — answer simply, explain steps clearly.

## 16. Starting a new session — copy-paste prompt
> "This is my project `Nil-fantosia/krishna-ai-studio`. Read `CLAUDE.md`, `HANDOFF.md` and
> `docs/PROJECT_DOCUMENTATION.md`, run `python tools/gpu_check.py`, then continue with the next unchecked
> task in the roadmap. Show me the plan before generating anything long."
