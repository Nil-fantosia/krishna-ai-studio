# 🪈 Krishna AI Studio

An AI content pipeline that turns a scripture-based story into a **published-ready animated
Hindi video series**: full YouTube episodes, vertical Shorts/Reels, thumbnails, captions and
SEO metadata. Runs with **₹0 in API costs**.

> Channel: *श्री कृष्ण लीला | AI एनिमेटेड सीरीज़* — Episode 1: श्री कृष्ण जन्म

📌 **Full documentation** → [docs/PROJECT_DOCUMENTATION.md](docs/PROJECT_DOCUMENTATION.md) ·
**New machine?** → [SETUP_GUIDE.md](SETUP_GUIDE.md) · **Status / next steps** → [HANDOFF.md](HANDOFF.md)

### v2 (in progress): cinematic pipeline
Screenplay with 102 shots and 14 character voices → locked character designs (SDXL + IP-Adapter)
→ real animation (Wan 2.2 image-to-video) → emotional Hindi voices (Indic Parler-TTS) → music,
SFX, effects. All open source, runs on your own NVIDIA GPU. The v1 pipeline below still works
for fast drafts.

## v1 pipeline (working)

## Pipeline

```
Series Bible (characters, style, voice)        config/series_bible.json
        +  Episode Script (Hindi, scene-wise)  episodes/ep01_krishna_janm.json
        ↓
1. Visual engine   studio/images.py     text-to-image per scene, fixed seeds, character tags
2. Voice engine    studio/voice.py      Hindi neural narration (Edge TTS, free)
3. Subtitles       studio/subtitles.py  Devanagari captions → burned-in .ass + YouTube .srt
4. Assembly        studio/assemble.py   Ken Burns camera moves, fades, music mix (FFmpeg)
5. Shorts cutter   studio/shorts.py     9:16 Shorts/Reels with hook title + big captions
6. SEO engine      studio/seo.py        title, description, chapters, tags, hashtags
        ↓
output/<episode>/  episode.mp4 · thumbnail.jpg · .hi.srt · youtube_metadata.json · shorts/*.mp4
```

## Run

```bash
# one-time: GPU PyTorch + diffusers (NVIDIA GPU, ~6 GB VRAM is enough)
pip install torch --index-url https://download.pytorch.org/whl/cu128
pip install -r requirements.txt diffusers transformers accelerate safetensors peft

python run_episode.py episodes/ep01_krishna_janm.json
```

Images default to **local SDXL + Lightning on your GPU** (free, no watermark; first run downloads
~7 GB to `../.cache/hf`). No GPU? Use `--images api` (free web API, watermarked, slower).

Options: `--skip-shorts`, `--music path/to/royalty_free.mp3` (or drop an mp3 in `assets/music/`),
`--out <folder>`.

Re-runs are cached: delete a file in `output/<episode>/images/` to regenerate only that scene.

## Making a new episode

Copy `episodes/ep01_krishna_janm.json`, then edit:
- `scenes[].narration` — Hindi narration (keep each scene 15–30 s)
- `scenes[].visual` — English image prompt; use `{KANSA}`, `{VASUDEVA}` etc. from the bible
- `scenes[].camera` — `zoom_in | zoom_out | pan_left | pan_right`
- `scenes[].chapter` — optional YouTube chapter title
- `shorts[]` — which scenes become Shorts/Reels and their hook text

## Tech stack

Python · FFmpeg (zoompan, libass) · edge-tts · text-to-image API · JSON-driven content

## Roadmap

- [x] **Phase 1** — script → images → voice → episode + Shorts + thumbnail + SEO
- [x] Local GPU image generation (SDXL + Lightning on RTX 4050) — free, no watermark
- [ ] LLM script writer (free-tier Gemini / local Ollama) from a series outline
- [ ] **Phase 2** — review dashboard + YouTube Data API / Instagram Graph API auto-publish
- [ ] **Phase 3** — analytics feedback loop (YouTube Analytics API) → multi-creator SaaS

## Content policy notes

- Each episode is an original, scripture-sourced story with human review — YouTube demonetizes
  mass-produced, repetitive content.
- Sources are cited in every description; deities are depicted respectfully.
- Only royalty-free / licensed music.
