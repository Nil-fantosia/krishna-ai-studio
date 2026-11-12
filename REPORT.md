# REPORT — where the project is (read this first on any PC)

**Last updated:** 2026-11-12 · office PC (RTX 2070 Super 8 GB) · updated before every push.
Deeper details: [HANDOFF.md](HANDOFF.md) (technical status) · [docs/learn/](docs/learn/) (what each phase taught).

## The product in one paragraph
**AI Studio** — a multi-agent system that runs YouTube / Instagram / Facebook channels: it finds
trending topics, finds the real story in scripture (RAG), writes a fact-checked Hindi script, makes the
video (images + Hindi voice + subtitles), writes posting text per platform, lets the owner approve on the
phone, and uploads. A dashboard runs many channels (ours + trial clients) with an AI Coach and chatbot.
First channel: **MythoLogic** (YouTube @mythologicdecoded, Hindu mythology, Hindi first, English audio later).

## Status
| Phase | What | Status |
|---|---|---|
| 1 | Local AI brain (Ollama qwen3:8b) + Director agent | ✅ |
| 2 | Scripture RAG (Ramayana, Mahabharata, Vishnu Purana) + Hindi engine (IndicTrans2) | ✅ |
| 3 | Trend Scout (YouTube API) + SEO agent + Fact-Checker | ✅ |
| 4 | Producer: script → images → voice → Short + NSFW safety gate | ✅ works, but **quality 2/10** (owner) |
| 5 | Approval + YouTube upload + **Studio dashboard / Coach / chatbot** | 🟡 built; YouTube connected; **upload paused** |
| 5b | **Dashboard redesign** for selling: All channels, Overview KPIs + insights, Analytics charts, dark mode | ✅ 2026-11-12 (UI in `ai/static/dashboard.html`) |
| — | **Quality sprint** (story, images, motion, voice, music) to reach ≥ 7/10 | ⏭ **NEXT** |
| 6 | Analyst + daily self-improving loop | ⏭ |
| 7 | Instagram/Facebook agents, English audio track, long videos | ⏭ |

## Decisions already made (don't re-ask)
- Brand **MythoLogic**; YouTube Brand channel on a dedicated Gmail (2-Step on). Google Cloud "studio"
  project + read-only API key on the owner's personal account; OAuth client there too (channel added as test user).
- One automation, separate agent per platform. Hindi + English on the SAME channel via multi-language audio.
- Budget: small budget OK — **owner approves every payment, no subscriptions / auto-renew, free trials
  first, max ₹5,000 in the first 3 months.** Free tiers of Kling/Hailuo/ElevenLabs = testing only (not commercial).
- Nothing is published until the owner rates the video ≥ 7/10.

## Next steps (in order)
1. Quality sprint on the Hanuman Short: story template + qwen3:14b writer → FLUX.1-schnell images + "Art
   Director" vision check (gemma3) → Chatterbox Hindi voice (MIT) → music/SFX → 2.5D parallax. Owner rates each step.
2. Owner signs up for free trials (Kling, Hailuo, ElevenLabs) → same scene compared side by side.
3. Optional ~₹500 one-time GPU rental test of Wan 2.2 14B (only with owner approval).
4. Then: calendar, Instagram/Facebook agents, YouTube API audit (uploads are private until approved).
5. Before selling the dashboard to real clients: login per client, client data privacy, online hosting.

## Daily commands (office PC)
```bash
python -m ai.dashboard                      # dashboard + approval (prints link with ?pin=)
python -m ai.trends                         # what's trending
python -m ai.director                       # story + script
python -m ai.seo                            # platform texts
python -m ai.producer                       # make the Short
python -m ai.platforms.youtube upload output/shorts/<id>   # only approved Shorts
```

## Setting up / switching to the other PC (home laptop)
`git pull` brings all code + docs. These are **NOT in git** (secrets or too big) — recreate or copy:
| Item | How |
|---|---|
| venv + models | `setup\setup_windows.ps1` (see SETUP_GUIDE.md §2 and §2b) |
| Ollama models | `ollama pull qwen3:8b` and `ollama pull bge-m3` |
| Hugging Face login | `..\venv\Scripts\hf.exe auth login` |
| Scripture index `data/rag/` | `python -m ai.rag.ingest --download` (~25 min) |
| `.env` (YouTube API key) | copy by USB / private drive — never by email or chat |
| `client_secret.json` + `data/secrets/` (YouTube login) | copy by USB, or run `python -m ai.platforms.youtube login` again |
| `output/` (videos), `data/trends/`, `data/channels/` (incl. growth `history.jsonl`) | regenerate (dashboard → Refresh), or copy if needed |
Home laptop note (HANDOFF): RTX 4050 6 GB → use profile `laptop_6gb`; video work is better on the office PC.
