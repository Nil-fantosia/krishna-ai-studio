# Phase 3 — Trend Scout, SEO agent, Fact-Checker

Goal: let real data decide *what* to make (trends), package each story *per platform* (SEO), and
verify the finished script (fact-check). Built 2026-11-10. First real scan: 264 videos, 610 quota units.

## What was built
| File | What it is |
|---|---|
| `ai/trends.py` | Trend Scout — official YouTube Data API v3 (search/videos/channels), quota counter, daily cache in `data/trends/`, stats + LLM trend brief; `--rebrief` redoes the brief with zero quota |
| `ai/seo.py` | SEO agent — one script → YouTube Short / Instagram Reel / Facebook Reel packages, few-shot from real top titles, code-checked limits, code-owned source citation + AI disclosure |
| `ai/director.py` | Trend-driven topics (explore/exploit), Fact-Checker agent with explicit verdicts, family-safe filter, MT clean-up, hook check |
| `config/niches.json` | `trend_queries`, family-friendly rule |
| `.env` (git-ignored) | `YOUTUBE_API_KEY=…` (read-only key, restricted to YouTube Data API v3) |

```bash
python -m ai.trends                 # scan (cached per day); --refresh to rescan, --rebrief for brief only
python -m ai.director               # topics now come from the latest trend brief (+1 explore topic)
python -m ai.seo [run.json]         # adds "seo" packages to the Director's run file
```

## Concepts
1. **Official APIs + quotas.** 10,000 free units/day; `search.list` costs 100, `videos/channels.list` cost 1
   per 50 ids. Cache results per day; never scrape.
2. **Secrets.** Key lives in `.env` (git-ignored), restricted to one API in Google Cloud, never printed —
   error messages show Google's message, not the URL (which contains the key).
3. **Outlier score = views ÷ subscribers.** A 12.7k-subscriber channel with 8.9 M views means the *topic
   and hook* went viral, not the channel's fame — the best signal for a new channel.
4. **Plain-code analytics first, LLM second.** Keyword counts, best hours, Shorts share are computed in
   code (exact, free); the LLM only writes the qualitative brief.
5. **Few-shot from live data.** The SEO agent sees today's real top titles as style examples.
6. **Explore vs exploit.** Director picks 3 trend topics + 1 random evergreen theme so we don't only copy
   the crowd and can discover new winners (a multi-armed-bandit idea; the Analyst will tune it in Phase 6).
7. **Code-owned fields.** The citation, AI disclosure and `#shorts` are added by code — the LLM can't
   forget or alter them. Rules the LLM keeps breaking (cover ≤ 5 words) are enforced in code.
8. **Verification agent.** A fact-checker compares each finished line with the passage. Lesson: an
   LLM judge needs an explicit **verdict field**; without it, it listed every line as an "error" with the
   correction "this is accurate" and the writer bloated the script to 388 words.
9. **Content policy as data.** "Family-friendly" is a niche rule + a `family_safe` flag the critic must
   set; unsafe ideas are dropped in code.

## Results
**Trend scan (Hindi mythology, India, last 30 days):** 83% of top videos are Shorts; Hanuman #1, then
Shiv–Parvati, Ramayan, Mahabharat; "अनसुनी कथा / क्यों…?" hooks; best publish hours 7–9 AM and 1 PM;
many top videos are folk horror (bhoot/chudail) — deliberately not copied (not scripture).

**Problems found and fixed while testing**
| Problem | Fix |
|---|---|
| Brief's seed queries were vague Hindi phrases | Code check (English, ≥ 4 words, no "stories") + retry |
| Writer swapped names (Usha dreams of Aniruddha, not Pradyumna) | Fact-Checker agent |
| Fact-checker false positives | Explicit `verdict` field, act only on "wrong" |
| IndicTrans2 degenerated ("हो.........") | Regex clean-up in code |
| Adult-themed story chosen (Vyasa) | Family-friendly rule + `family_safe` filter |

## Known gaps → next
- **No Shiva Purana / Bhagavata Purana** text (no public-domain English found on Gutenberg) → Shiva and
  much of Krishna's childhood are under-covered while they trend. Look for other PD sources.
- Retrieval sometimes prefers the Mahabharata's short Ramayana retelling over Valmiki → boost the
  Ramayana for Rama/Hanuman queries.
- On-screen hook translated from English is weak → Producer uses the SEO agent's Hindi `cover_text`.
- Brief still returns a few junk queries ("full movie release") — harmless (no scripture match).
