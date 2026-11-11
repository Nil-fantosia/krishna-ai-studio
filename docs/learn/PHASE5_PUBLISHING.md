# Phase 5 — Approval page + publishing (in progress)

Goal: a person approves every Short on the phone; platform agents post only approved Shorts.
Started 2026-11-11. Brand: **MythoLogic** (channel = Brand Account on a new dedicated Gmail with
2-Step Verification; studio-wide Google Cloud project stays on the owner's personal account).

## Built so far
| File | What it is |
|---|---|
| `ai/approve.py` | Phone review page (stdlib `http.server`): list → watch → edit YT/IG/FB texts → Approve / Reject (reason required) → `post.json` status + review history |
| `ai/platforms/youtube.py` | YouTube agent: OAuth 2.0 + PKCE written from scratch, token refresh, resumable upload, Hindi captions upload, `publishAt` scheduling; refuses anything not `approved` |

```bash
python -m ai.approve                          # prints http://<LAN-IP>:8765/?pin=XXXXXX for the phone
python -m ai.platforms.youtube login          # once: log in as the MythoLogic account, click Allow
python -m ai.platforms.youtube upload output/shorts/<id>
```
Status flow in `post.json`: `waiting_for_approval` → `approved` / `rejected` → `scheduled` / `posted`.

## Concepts
1. **Human-in-the-loop.** Automation makes; a person publishes. Rejections need a reason → future
   training signal for the Analyst (Phase 6).
2. **A web app is just HTTP.** `http.server` + HTML forms; GET shows, POST changes, 303 redirects back.
3. **Range requests.** Phones play/seek video with `Range: bytes=…` → server answers 206 Partial Content.
4. **Small-surface security.** PIN per run (cookie after first visit), whitelist of servable files,
   id regex (no path traversal), HTML-escaping of all text. Tested: no/wrong PIN → 403, `.env`/`post.json`
   → 404.
5. **API key vs OAuth.** An API key identifies the *app* (read public data). Uploading acts *as a user*
   → the channel owner must grant consent via OAuth. One OAuth client can serve many channels.
6. **PKCE.** Send SHA-256(verifier) first, the verifier only at the token exchange → a stolen code is
   useless. Verified against the RFC 7636 test vector.
7. **Access vs refresh token.** Short-lived access token for calls; long-lived refresh token to get new
   ones. In consent-screen "Testing" mode Google expires refresh tokens after 7 days → publish the app
   (or re-login weekly) before running unattended.
8. **Resumable upload.** Metadata first → upload URL → file in 8 MB chunks (308 = continue).

## Google rules to know
- New API projects (created after 28 Jul 2020) upload as **private (locked)** until they pass the YouTube
  API **compliance audit** → apply early; until then publish manually from YouTube Studio after upload,
  or upload by hand from the approval page download.
- `videos.insert` costs quota units (check the current cost in the API docs) out of 10,000/day.

## Studio dashboard + Channel Coach + Assistant (2026-11-11, owner's SaaS idea)
| File | What it is |
|---|---|
| `ai/coach.py` | Analyses ANY channel from public data (≈3 quota units: channels → uploads playlist → videos), metrics in code, LLM coaching report |
| `ai/assistant.py` | Chatbot: install help grounded in SETUP_GUIDE/README/docs (BM25 RAG) + channel facts; pasted @handle → analysed + saved as a lead |
| `ai/dashboard.py` | One page for all channels: switcher, Overview, Content (approval), Coach, Assistant, "+ Add channel" (trial) |

```bash
python -m ai.dashboard        # replaces ai.approve (same PIN + review pages inside)
python -m ai.coach @handle --save <key>
```
Lessons: (1) give the LLM **facts as sentences with units** — raw JSON made it say "82k" for 82 and compare
Shorts with long videos that didn't exist; (2) where accuracy matters, **show the structured report**
instead of letting a small model re-write it (it rambled and repeated); (3) Hinglish questions miss an
English BM25 index → always include the setup guide for install questions; (4) don't index private notes
(HANDOFF/CLAUDE.md) in a client-facing bot.
Known gaps: coach "video ideas" can be invented stories → route them through the Director's scripture
check; client data/privacy, per-client OAuth and multi-user login needed before real clients.

## Next
- Owner: OAuth Desktop client in the studio project, MythoLogic Gmail as test user → `client_secret.json`.
- Then: first private test upload, calendar (best hours 7–9 AM / 1 PM IST, 1 Short/day), Instagram +
  Facebook agents (Meta Graph API), multi-language audio plan for English.
- Producer: pick the cover from the first shot that shows the main character.
