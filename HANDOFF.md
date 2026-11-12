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
1. **Screenplay** — DONE (rewritten 2026-11-10 for the new style reference
   https://www.youtube.com/watch?v=AWUM2hSW6TI — Pixar-like 3D, narrator-led, "3 सीख" ending):
   - Ep1 `episodes/ep01_screenplay.json` "भगवान क्यों आए?" — 82 shots, ~9.5 min, Bhagavata 10.1–10.2
   - Ep2 `episodes/ep02_screenplay.json` "श्री कृष्ण जन्म लीला" — 84 shots, ~9 min, Bhagavata 10.3–10.5
   - Each has 3 Insta/FB/YT shorts under the `shorts` key (hook, shot list, post text).
   - Readable: `episodes/SCREENPLAY_EP01.md` / `_EP02.md` (`python tools/screenplay_report.py <json>`).
   - Old 102-shot combined draft archived in `episodes/archive/`.
2. **Character lock** — IN PROGRESS: `tools/character_sheets.py` makes 4 design options each for
   BABY_KRISHNA, KANSA, VASUDEVA, DEVAKI (DreamShaper XL Lightning). **User must pick one per
   character** → save as `output/characters/<NAME>/chosen.png` (these are committed to git).
3. **Animation** — CODE WRITTEN, NOT YET TESTED: `studio/animate.py` (Wan 2.2 I2V via diffusers).
   Needs a 12 GB+ GPU; user will test on a powerful company PC with `tools/test_shots.py`.
4. **Voices** — CODE WRITTEN, NOT YET TESTED: `studio/voices.py` (AI4Bharat Indic Parler-TTS,
   per-character descriptions in `config/voices.json`).
5. **Finish** — TODO: full v2 episode renderer (stills → animate → voices → music/SFX →
   effects/grade → subtitles), music via ACE-Step (Apache 2.0), RIFE interpolation, Real-ESRGAN.

## New direction (2026-11-10): multi-agent AI automation, built from scratch to learn
Owner's goal: a niche-agnostic system — Director (trends → ideas → scripts) → Producer (video, shorts)
→ SEO (titles, tags, timing) → owner approval → Publisher (calendar, YouTube/Instagram/Facebook upload)
→ Analyst (metrics → lessons → back to Director), with shared RAG memory. Hindu mythology is niche #1.
- **Phase 1 DONE:** Ollama 0.40.16 + `qwen3:8b`; `ai/llm.py` (client from scratch, structured JSON),
  `ai/director.py` (brainstorm → critic → writer → self-check, quality gate), `config/niches.json`.
  Notes + results: `docs/learn/PHASE1_LLM_AND_FIRST_AGENT.md`. Finding: architecture works, but the 8B
  model invents scripture details and writes weak Hindi → gate refuses.
- **Phase 2 DONE:** RAG from scratch — `ai/rag/ingest.py` (Gutenberg Ramayana, Mahabharata, Vishnu
  Purana → 13,674 cited chunks, bge-m3 embeddings via Ollama), `ai/rag/store.py` (cosine + BM25 + RRF),
  grounded Director (quote-checked ideas, critic vs passage, English-first → Hindi). Faithfulness 9/10
  vs ≤6 before. Weakest link now: Hindi translation quality. Notes: `docs/learn/PHASE2_RAG.md`.
  Rebuild index on a new PC: `python -m ai.rag.ingest --download` (`data/` is git-ignored).
- Architecture decided: ONE automation = shared core (Director, Producer, memory, Analyst) + one agent
  per platform (YouTube long, YouTube Shorts, Instagram incl. carousels, Facebook) with its own
  strategy/analytics; platform agents can request stories from the Director.
- Channels decided: `config/channels.json` — `hi_mythology` active, `en_mythology` in 1-2 months.
- **Phase 2b DONE (eval):** `ai/eval/hindi_eval.py` (chrF from scratch + code checks + side-by-side).
  Winner: IndicTrans2-1B + qwen3:8b glossary post-edit with a code guard (chrF 54.1 vs 38.1 baseline),
  set in `config/channels.json` → `"translator"`. Writer now retells old translations in modern English
  with an exact word budget. Notes: `docs/learn/PHASE2B_EVAL.md`.
- Hugging Face login done (token in `~/.cache/huggingface/token`; code sets `HF_TOKEN_PATH`).
  Indic Parler-TTS voice works (3 test lines in `output/voice_test/`). IndicTrans2 runs AI4Bharat's
  remote model code — reviewed + approved by owner; safetensors only.
- Ollama models on this PC: qwen3:8b, bge-m3 (needed); qwen3:14b, gemma3:12b (eval only, can delete).
- **Phase 3 DONE:** `ai/trends.py` (Trend Scout, official YouTube Data API, key in git-ignored `.env`,
  created on owner's personal Google account — move to a business account before launch),
  `ai/seo.py` (YouTube/Instagram/Facebook packages), Director: trend-driven topics (explore/exploit),
  Fact-Checker agent, family-safe filter. Notes: `docs/learn/PHASE3_TRENDS_SEO.md`.
  Findings: 83% of top niche videos are Shorts; Hanuman > Shiv–Parvati > Ramayan > Mahabharat.
- Gaps: no Shiva Purana / Bhagavata text; on-screen hook should come from SEO `cover_text`.
- **Phase 4 DONE:** `ai/producer.py` — Director run → 9:16 stills (SDXL) → Hindi narrator (Parler) →
  Ken Burns → Hindi subtitles → `output/shorts/<run>/short.mp4` + `cover.jpg` + `captions.srt` +
  `post.json` (status `waiting_for_approval`). ~7 min per 50 s Short. `ai/safety.py`: every image
  NSFW-checked (v2 had a merged topless Shiva/Ganga figure — deleted; fixes: modesty negatives, one
  character per shot, name→fixed adult design via bible `aliases`). Notes: `docs/learn/PHASE4_PRODUCER.md`.
  First Shorts: Ganga (Mahabharata) v3 + Hanuman/Mainaka. No music yet.

## Phase 5 status (2026-11-11)
- Brand decided: **MythoLogic** (umbrella: stories, rahasya, science/history angles). Owner created a new
  dedicated Gmail + 2SV + YouTube Brand channel. Studio-wide Google Cloud project stays on the owner's
  personal account (API key there). Hindi first; English later via YouTube multi-language audio on the
  SAME channel; playlists by topic.
- Built: `ai/approve.py` (phone review page, PIN, tested) and `ai/platforms/youtube.py` (OAuth+PKCE from
  scratch, resumable upload, captions, scheduling; untested until `client_secret.json` exists).
  Notes: `docs/learn/PHASE5_PUBLISHING.md`.
- **Waiting on owner:** OAuth consent screen (External, MythoLogic Gmail as test user) + OAuth client
  "Desktop app" in the studio project → `client_secret.json` in project root. Then
  `python -m ai.platforms.youtube login` with the MythoLogic account.
- YouTube OAuth connected to **MythoLogic** (@mythologicdecoded, UCTnl6Y0io_rX4hAsqmeHR_w); token in
  `data/secrets/` (git-ignored). Upload NOT tested: owner rated the 2 Shorts 2/10 → publishing paused
  until a quality sprint reaches ≥7/10 (story template, FLUX + Art-Director image check, Chatterbox voice,
  music/SFX, 2.5D parallax; then free-trial tests of Kling/Hailuo/ElevenLabs + optional ~₹500 GPU test).
- Budget rules (owner, 2026-11-11): small budget OK; approval before ANY payment; NO subscriptions /
  auto-renew; free trials first; cap ₹5,000 for the first 3 months. Free tiers of Kling/Hailuo/ElevenLabs
  are not licensed for commercial use (testing only).
- **Studio dashboard built** (owner's SaaS idea): `python -m ai.dashboard` — channel switcher, Overview,
  Content/approval, Coach (any channel's public data → report), Assistant chatbot (install help + channel
  advice, local LLM). Demo lead: `lead_rojjekkahani`. Notes in `docs/learn/PHASE5_PUBLISHING.md`.
- **Dashboard redesign (2026-11-12, to sell the platform):** UI moved to `ai/static/dashboard.html`
  (sidebar, light/dark, plain SVG charts, no libraries). Pages: All channels (portfolio), Overview (6 KPIs,
  every-video log-scale chart, computed insights, top videos), Analytics (best hour/day, hit distribution,
  upload rhythm, top/weak videos, title words), Content (cover cards), AI Coach, Assistant. Each refresh
  appends `data/channels/<key>/history.jsonl` → growth line after 2+ snapshots. Every chart has a Table view.
- Still to build: calendar/queue, Instagram + Facebook agents (needs Page + IG Professional + Meta app),
  apply for YouTube API audit (uploads are private-locked until then).

## Phase 5 plan (original) — approval + auto-posting
Owner does at home (message given 2026-11-10): business Google account + 2-Step Verification, YouTube
Brand channel, Google Cloud OAuth **Desktop** client JSON (secret — bring on USB, put in project root as
`client_secret.json`, git-ignore it), Instagram Professional account linked to a Facebook Page,
Meta developer app (Business type), channel name options, OK on 1 Short/day.
Build:
1. `ai/approve.py` — local web review page (phone on same Wi-Fi): video + texts, Approve / Reject / edit.
2. `ai/platforms/youtube.py` — OAuth (token cached, git-ignored), resumable upload, `publishAt` schedule,
   captions.srt upload. New API projects upload as private until Google's audit → apply early.
3. `ai/platforms/instagram.py`, `facebook.py` — Graph API Reels publishing (needs Page token in `.env`).
4. `ai/calendar.py` — queue of approved posts, best hours from trends (7–9 AM / 1 PM IST), 1 Short/day.
Also before launch: move YouTube API key to the business account; add `client_secret*.json`,
`token*.json` to `.gitignore`.
- Video: Wan 2.2 5B ran in 8 GB mode but ~81 s/step (~1 h per clip) → model **deleted** 2026-11-10
  (32 GB) to clean up; re-download only on a 12 GB+ GPU or to try a Q8 GGUF build.
- Character sheets (11 × 4, Pixar style) in `output/characters/`; Kansa good, Baby Krishna not blue,
  Vishnu not four-armed → prompt weighting / LoRA later.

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
