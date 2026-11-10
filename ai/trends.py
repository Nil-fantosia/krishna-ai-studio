"""Trend Scout — what is going viral in our niche right now (official YouTube Data API v3 only).

    python -m ai.trends                      # scan channel hi_mythology, last 30 days (~600 quota units)
    python -m ai.trends --days 14 --refresh  # ignore today's cache

Steps:
  1. SEARCH   search.list per niche query: region, language, last N days, sorted by views (100 units each)
  2. ENRICH   videos.list (views, likes, comments, duration, tags) + channels.list (subscribers) — 1 unit/50
  3. MEASURE  views/day, outlier = views ÷ subscribers (topic beat the channel's size), Short vs long,
              publish hour in the audience's timezone
  4. PATTERNS plain-code stats: top keywords, best publish hours, Shorts share, typical durations
  5. BRIEF    the LLM reads the top titles + stats and writes a TrendBrief (hot topics, title patterns,
              English seed queries the Director can look up in the scripture index)
Results are cached per day in data/trends/ (git-ignored) to save quota.
API key: YOUTUBE_API_KEY in the environment or in .env (git-ignored). Never printed or logged.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

import requests
from pydantic import BaseModel, Field

from .llm import LLM

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "trends"
API = "https://www.googleapis.com/youtube/v3"
STOP = set("the a of and in to is on ki ka ke ko se hai me mein aur ek kya kaise kyun kyon ne bhi tha "
           "थी था है हैं की का के को से में और एक क्या कैसे क्यों ने भी जी shorts short video story hindi "
           "katha kahani new full part episode".split())


def api_key() -> str:
    key = os.environ.get("YOUTUBE_API_KEY")
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith("YOUTUBE_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key or key.startswith("paste_"):
        raise SystemExit("No YOUTUBE_API_KEY. Put it in .env (see HANDOFF.md / Phase 3 guide).")
    return key


class YouTube:
    """Tiny client for 3 read-only endpoints. Counts quota so we stay inside the free 10,000/day."""

    def __init__(self):
        self.key, self.units = api_key(), 0

    def _get(self, endpoint: str, cost: int, **params) -> dict:
        r = requests.get(f"{API}/{endpoint}", params=params | {"key": self.key}, timeout=30)
        if r.status_code != 200:  # show Google's message, never the URL (it contains the key)
            raise SystemExit(f"YouTube API {endpoint} error {r.status_code}: "
                             f"{r.json().get('error', {}).get('message', r.text[:200])}")
        self.units += cost
        return r.json()

    def search(self, q: str, region: str, lang: str, after: datetime, n: int = 50) -> list[str]:
        d = self._get("search", 100, part="id", q=q, type="video", regionCode=region,
                      relevanceLanguage=lang, order="viewCount", maxResults=n,
                      publishedAfter=after.strftime("%Y-%m-%dT%H:%M:%SZ"))
        return [it["id"]["videoId"] for it in d.get("items", [])]

    def videos(self, ids: list[str]) -> list[dict]:
        out = []
        for i in range(0, len(ids), 50):
            out += self._get("videos", 1, part="snippet,statistics,contentDetails",
                             id=",".join(ids[i:i + 50])).get("items", [])
        return out

    def channels(self, ids: list[str]) -> dict[str, int]:
        subs = {}
        for i in range(0, len(ids), 50):
            for it in self._get("channels", 1, part="statistics", id=",".join(ids[i:i + 50])).get("items", []):
                subs[it["id"]] = int(it["statistics"].get("subscriberCount", 0) or 0)
        return subs


def iso_seconds(d: str) -> int:
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return 0
    days, h, mi, s = (int(x or 0) for x in m.groups())
    return days * 86400 + h * 3600 + mi * 60 + s


# ---------- the LLM's part: a structured trend brief ----------

class HotTopic(BaseModel):
    topic: str = Field(description="short English name of a story/deity/theme, e.g. 'Hanuman's devotion'")
    evidence: list[str] = Field(description="2-4 exact titles from the list that show this trend")
    why: str = Field(description="one English sentence: why viewers click this")


class TrendBrief(BaseModel):
    hot_topics: list[HotTopic] = Field(description="5-8 topics, strongest first")
    title_patterns: list[str] = Field(description="4-6 reusable title patterns seen in the top titles")
    seed_queries: list[str] = Field(description="6-10 English search queries for SPECIFIC scripture "
                                                "episodes related to the hot topics (Ramayana, Mahabharata, "
                                                "Vishnu Purana), e.g. 'Hanuman finds Sita in Lanka'")


class Scout:
    def __init__(self, channel: str = "hi_mythology", llm: LLM | None = None):
        channels = json.loads((ROOT / "config" / "channels.json").read_text(encoding="utf-8"))
        niches = json.loads((ROOT / "config" / "niches.json").read_text(encoding="utf-8"))
        self.channel_key, self.channel = channel, channels[channel]
        self.niche = niches[self.channel["niche"]]
        self.tz = ZoneInfo(self.channel.get("timezone", "Asia/Kolkata"))
        self.llm = llm or LLM()

    def collect(self, days: int) -> tuple[list[dict], int]:
        yt = YouTube()
        after = datetime.now(timezone.utc) - timedelta(days=days)
        ids: list[str] = []
        for q in self.niche["trend_queries"]:
            found = yt.search(q, self.channel["region"], self.channel["language"], after)
            print(f"  search '{q}': {len(found)} videos", flush=True)
            ids += [i for i in found if i not in ids]
        vids = yt.videos(ids)
        subs = yt.channels(list({v["snippet"]["channelId"] for v in vids}))
        now = datetime.now(timezone.utc)
        rows = []
        for v in vids:
            sn, st = v["snippet"], v.get("statistics", {})
            pub = datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
            views = int(st.get("viewCount", 0) or 0)
            age = max((now - pub).total_seconds() / 86400, 0.5)
            dur = iso_seconds(v.get("contentDetails", {}).get("duration", ""))
            s = subs.get(sn["channelId"], 0)
            rows.append({"id": v["id"], "title": sn["title"], "channel": sn["channelTitle"],
                         "published": sn["publishedAt"], "hour_local": pub.astimezone(self.tz).hour,
                         "weekday": pub.astimezone(self.tz).strftime("%a"), "views": views,
                         "likes": int(st.get("likes", st.get("likeCount", 0)) or 0),
                         "comments": int(st.get("commentCount", 0) or 0), "subscribers": s,
                         "views_per_day": round(views / age), "outlier": round(views / max(s, 1000), 2),
                         "duration_s": dur, "is_short": dur <= 180, "tags": sn.get("tags", [])[:15]})
        return rows, yt.units

    @staticmethod
    def patterns(rows: list[dict]) -> dict:
        top = sorted(rows, key=lambda r: -r["views_per_day"])[: max(len(rows) // 4, 10)]
        words = Counter(w for r in top for w in re.findall(r"[\wऀ-ॿ]+", r["title"].lower())
                        if w not in STOP and len(w) > 2 and not w.isdigit())
        by_hour = defaultdict(list)
        for r in rows:
            by_hour[r["hour_local"]].append(r["views_per_day"])
        hours = sorted(((h, median(v), len(v)) for h, v in by_hour.items() if len(v) >= 3),
                       key=lambda x: -x[1])
        shorts = [r for r in top if r["is_short"]]
        longs = [r for r in top if not r["is_short"]]
        return {"videos": len(rows), "top_n": len(top),
                "top_keywords": words.most_common(25),
                "best_hours_local": [{"hour": h, "median_views_per_day": round(m), "videos": n}
                                     for h, m, n in hours[:5]],
                "shorts_share_of_top": round(len(shorts) / max(len(top), 1), 2),
                "median_long_minutes": round(median([r["duration_s"] for r in longs]) / 60, 1) if longs else None,
                "median_views_per_day_top": round(median([r["views_per_day"] for r in top]))}

    def brief(self, rows: list[dict], stats: dict) -> TrendBrief:
        top = sorted(rows, key=lambda r: -r["views_per_day"])[:30]
        outliers = sorted((r for r in rows if r["subscribers"] < 200_000), key=lambda r: -r["outlier"])[:10]
        listing = "\n".join(f"- {r['title']}  ({r['views_per_day']:,} views/day, "
                            f"{'Short' if r['is_short'] else str(r['duration_s'] // 60) + ' min'})" for r in top)
        small = "\n".join(f"- {r['title']}  (outlier ×{r['outlier']}, {r['subscribers']:,} subs)" for r in outliers)
        ask = (f"These are the most-watched {self.niche['name']} videos of the last weeks in "
               f"{self.channel['region']}.\nTOP BY VIEWS/DAY:\n{listing}\n\nSMALL CHANNELS THAT WENT VIRAL "
               f"(topic beat channel size):\n{small}\n\nTOP KEYWORDS: {stats['top_keywords'][:15]}\n\n"
               "Write a trend brief in ENGLISH. Only name topics you can prove with titles from the lists. "
               "seed_queries must be specific scripture EPISODES in English, naming characters and the event "
               "(e.g. 'Hanuman burns Lanka with his tail', 'Shiva marries Parvati after her penance'), never "
               "vague categories like 'Ramayana stories'.")
        msgs = [{"role": "system", "content": "You are a YouTube trend analyst."}, {"role": "user", "content": ask}]
        brief = self.llm.structured(msgs, TrendBrief, temperature=0.3)
        for _ in range(2):  # reflection loop with a code check — the 8B model drifts to vague Hindi phrases
            bad = [q for q in brief.seed_queries if re.search(r"[ऀ-ॿ]", q) or len(q.split()) < 4
                   or re.search(r"\b(stories|tales|katha|kahani)\b", q, re.I)]
            if len(brief.seed_queries) >= 6 and not bad:
                break
            msgs += [{"role": "assistant", "content": brief.model_dump_json()},
                     {"role": "user", "content": f"These seed_queries are not usable: {bad or 'too few'}. Give 6-10 "
                      "English queries, each a specific episode with named characters and an action, at least "
                      "4 words. Keep everything else, but write hot_topics and title_patterns in English."}]
            brief = self.llm.structured(msgs, TrendBrief, temperature=0.3)
        return brief

    def rebrief(self) -> Path:
        """Rebuild only the LLM brief from today's cached videos — costs no API quota."""
        d = latest(self.channel_key)
        if not d:
            raise SystemExit("no cached scan yet — run without --rebrief first")
        d["brief"] = self.brief(d["videos"], d["stats"]).model_dump()
        out = sorted(CACHE.glob(f"*_{self.channel_key}.json"))[-1]
        out.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        self.show(d)
        return out

    def run(self, days: int = 30, refresh: bool = False) -> Path:
        CACHE.mkdir(parents=True, exist_ok=True)
        out = CACHE / f"{datetime.now():%Y%m%d}_{self.channel_key}.json"
        if out.exists() and not refresh:
            print(f"[scout] using today's cache {out.name} (use --refresh to rescan)")
            return out
        print(f"[scout] scanning {len(self.niche['trend_queries'])} queries, last {days} days, "
              f"region {self.channel['region']}…", flush=True)
        rows, units = self.collect(days)
        stats = self.patterns(rows)
        print(f"[scout] {len(rows)} videos, {units} quota units used. Building trend brief…", flush=True)
        brief = self.brief(rows, stats)
        out.write_text(json.dumps({"channel": self.channel_key, "days": days, "quota_units": units,
                                   "scanned_at": datetime.now().isoformat(timespec="seconds"),
                                   "stats": stats, "brief": brief.model_dump(), "videos": rows},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
        self.show(json.loads(out.read_text(encoding="utf-8")))
        print(f"[scout] saved {out}")
        return out

    @staticmethod
    def show(d: dict):
        s, b = d["stats"], d["brief"]
        print(f"\n=== TREND BRIEF ({d['days']} days, {s['videos']} videos) ===")
        for t in b["hot_topics"]:
            print(f"🔥 {t['topic']} — {t['why']}\n     e.g. {t['evidence'][0]}")
        print("\nTitle patterns:", *[f"  • {p}" for p in b["title_patterns"]], sep="\n")
        print("\nBest publish hours (local):",
              ", ".join(f"{h['hour']}:00 ({h['median_views_per_day']:,}/day)" for h in s["best_hours_local"]))
        print(f"Shorts share of top videos: {s['shorts_share_of_top']:.0%} | typical long video: "
              f"{s['median_long_minutes']} min")
        print("Keywords:", ", ".join(w for w, _ in s["top_keywords"][:12]))
        print("Seed queries for the Director:", *[f"  → {q}" for q in b["seed_queries"]], sep="\n")


def latest(channel: str = "hi_mythology") -> dict | None:
    files = sorted(CACHE.glob(f"*_{channel}.json"))
    return json.loads(files[-1].read_text(encoding="utf-8")) if files else None


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="hi_mythology")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--rebrief", action="store_true", help="redo only the AI brief from cache (no quota)")
    args = ap.parse_args()
    s = Scout(args.channel)
    s.rebrief() if args.rebrief else s.run(args.days, args.refresh)


if __name__ == "__main__":
    main()
