"""Channel Coach — analyses ANY YouTube channel from public data and writes a coaching report.

    python -m ai.coach @SomeCreator            # handle, channel URL or UC... id
    python -m ai.coach UCTnl6Y0io_rX4hAsqmeHR_w --save hi_mythology

Data (official YouTube Data API, read-only key, ~3 quota units per channel — no search calls):
  channels.list (stats + uploads playlist) → playlistItems.list (last 50 uploads) → videos.list (stats).
Metrics computed in plain code: views/day per video, median/top, Shorts vs long share and how each
performs, upload frequency, best weekday/hour (by views/day), engagement (likes+comments per 1k views),
title keywords and length of the top vs bottom videos.
The LLM then turns the numbers into a report: strengths, problems, 5 concrete actions, 5 video ideas.
Only public data — a creator's private analytics (watch time, CTR, revenue) need their own OAuth later.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from .llm import LLM
from .trends import STOP, YouTube, iso_seconds

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ROOT / "data" / "channels"


class Report(BaseModel):
    summary: str = Field(description="2-3 sentences: what this channel is and how it is doing")
    strengths: list[str] = Field(description="3 strengths, each proven by a number from the data")
    problems: list[str] = Field(description="3 problems, each proven by a number from the data")
    actions: list[str] = Field(description="5 concrete next actions for the next 30 days")
    video_ideas: list[str] = Field(description="5 specific video ideas that fit what already works on this channel")


def resolve(yt: YouTube, ref: str) -> dict:
    """Accepts @handle, a youtube.com URL, or a UC… channel id."""
    ref = ref.strip()
    m = re.search(r"(UC[\w-]{22})", ref)
    handle = None if m else (re.search(r"@([\w.\-]+)", ref) or [None, ref.lstrip("@")])[1]
    params = {"part": "snippet,statistics,contentDetails"}
    params |= {"id": m.group(1)} if m else {"forHandle": "@" + handle}
    items = yt._get("channels", 1, **params).get("items", [])
    if not items:
        raise ValueError(f"channel not found: {ref}")
    return items[0]


def analyse(ref: str, tz: str = "Asia/Kolkata") -> dict:
    yt = YouTube()
    ch = resolve(yt, ref)
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    try:
        pl = yt._get("playlistItems", 1, part="contentDetails", playlistId=uploads, maxResults=50).get("items", [])
    except SystemExit:  # brand-new channel: the uploads playlist doesn't exist until the first upload
        pl = []
    vids = yt.videos([p["contentDetails"]["videoId"] for p in pl]) if pl else []
    now, zone = datetime.now(timezone.utc), ZoneInfo(tz)
    rows = []
    for v in vids:
        st, sn = v.get("statistics", {}), v["snippet"]
        pub = datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
        views = int(st.get("viewCount", 0) or 0)
        age = max((now - pub).total_seconds() / 86400, 0.5)
        dur = iso_seconds(v.get("contentDetails", {}).get("duration", ""))
        eng = (int(st.get("likeCount", 0) or 0) + int(st.get("commentCount", 0) or 0)) * 1000 / max(views, 1)
        rows.append({"id": v["id"], "title": sn["title"], "published": sn["publishedAt"][:10],
                     "weekday": pub.astimezone(zone).strftime("%a"), "hour": pub.astimezone(zone).hour,
                     "views": views, "views_per_day": round(views / age), "duration_s": dur,
                     "is_short": dur <= 180, "engagement_per_1k": round(eng, 1)})
    s = ch["statistics"]
    profile = {"channel_id": ch["id"], "title": ch["snippet"]["title"],
               "handle": ch["snippet"].get("customUrl"), "country": ch["snippet"].get("country"),
               "created": ch["snippet"]["publishedAt"][:10],
               "subscribers": int(s.get("subscriberCount", 0) or 0), "total_views": int(s.get("viewCount", 0) or 0),
               "video_count": int(s.get("videoCount", 0) or 0), "analysed_at": now.isoformat(timespec="seconds"),
               "quota_units": yt.units, "recent": rows, "metrics": metrics(rows)}
    return profile


def metrics(rows: list[dict]) -> dict:
    if not rows:
        return {"note": "no public uploads yet"}
    by = lambda key: sorted(rows, key=lambda r: -r[key])  # noqa: E731
    shorts, longs = [r for r in rows if r["is_short"]], [r for r in rows if not r["is_short"]]
    dates = sorted(r["published"] for r in rows)
    span = max((datetime.fromisoformat(dates[-1]) - datetime.fromisoformat(dates[0])).days, 1)
    wd, hr = defaultdict(list), defaultdict(list)
    for r in rows:
        wd[r["weekday"]].append(r["views_per_day"])
        hr[r["hour"]].append(r["views_per_day"])
    top, bottom = by("views_per_day")[: max(len(rows) // 5, 3)], by("views_per_day")[-max(len(rows) // 5, 3):]
    words = lambda rs: Counter(w for r in rs for w in re.findall(r"[\wऀ-ॿ]+", r["title"].lower())  # noqa: E731
                               if w not in STOP and len(w) > 2 and not w.isdigit())
    med = lambda rs, k: round(median([r[k] for r in rs])) if rs else None  # noqa: E731
    return {
        "videos_analysed": len(rows), "uploads_per_week": round(len(rows) / span * 7, 1),
        "median_views_per_day": med(rows, "views_per_day"),
        "shorts_share": round(len(shorts) / len(rows), 2),
        "median_views_per_day_shorts": med(shorts, "views_per_day"),
        "median_views_per_day_long": med(longs, "views_per_day"),
        "median_long_minutes": round(median([r["duration_s"] for r in longs]) / 60, 1) if longs else None,
        "median_engagement_per_1k": med(rows, "engagement_per_1k"),
        "best_weekdays": sorted(((d, round(median(v))) for d, v in wd.items() if len(v) >= 2), key=lambda x: -x[1])[:3],
        "best_hours": sorted(((h, round(median(v))) for h, v in hr.items() if len(v) >= 2), key=lambda x: -x[1])[:3],
        "top_videos": [{"title": r["title"], "views_per_day": r["views_per_day"], "short": r["is_short"]} for r in top],
        "weak_videos": [{"title": r["title"], "views_per_day": r["views_per_day"], "short": r["is_short"]} for r in bottom],
        "top_title_words": words(top).most_common(10), "weak_title_words": words(bottom).most_common(10),
        "median_title_len_top": med([{"l": len(r["title"])} for r in top], "l"),
    }


def facts_text(profile: dict) -> str:
    """Numbers as plain sentences WITH units. Raw JSON made the 8B model misread 82 as '82k' and
    compare Shorts with long videos that didn't exist — so code states the facts unambiguously."""
    m, p = profile["metrics"], profile
    if "videos_analysed" not in m:
        return f"Channel '{p['title']}' has {p['subscribers']:,} subscribers and no public videos yet."
    lines = [f"Channel: {p['title']} (created {p['created']}).",
             f"Subscribers: {p['subscribers']:,}. Total channel views: {p['total_views']:,}. Videos: {p['video_count']}.",
             f"Analysed the last {m['videos_analysed']} uploads; about {m['uploads_per_week']} uploads per week.",
             f"Typical (median) video gets {m['median_views_per_day']:,} views per day.",
             f"Shorts are {round(m['shorts_share'] * 100)}% of uploads."]
    lines.append(f"Shorts: median {m['median_views_per_day_shorts']:,} views per day." if m["median_views_per_day_shorts"] is not None
                 else "There are NO Shorts.")
    lines.append(f"Long videos: median {m['median_views_per_day_long']:,} views per day, typical length "
                 f"{m['median_long_minutes']} minutes." if m["median_views_per_day_long"] is not None
                 else "There are NO long videos at all (so long-video earnings are not possible yet).")
    lines.append(f"Likes+comments per 1,000 views (median): {m['median_engagement_per_1k']}.")
    if m["best_weekdays"]:
        lines.append("Best upload weekdays by median views/day: " +
                     ", ".join(f"{d} ({v:,}/day)" for d, v in m["best_weekdays"]) + ".")
    lines.append("Best performing videos: " + "; ".join(
        f"'{t['title']}' ({t['views_per_day']:,} views/day, {'Short' if t['short'] else 'long'})" for t in m["top_videos"]) + ".")
    lines.append("Weakest videos: " + "; ".join(
        f"'{t['title']}' ({t['views_per_day']:,} views/day)" for t in m["weak_videos"]) + ".")
    return "\n".join(lines)


def coach(profile: dict, llm: LLM | None = None) -> dict:
    llm = llm or LLM()
    ask = ("You are a YouTube growth coach. Using ONLY the facts below (public data), write a coaching report. "
           "Quote numbers exactly as written (do not add 'k' or change units). Compare the best and weakest "
           "video TITLES/TOPICS to find what the audience wants. Do not judge single words from a few titles. "
           "Be honest and practical; never promise earnings. Video ideas must fit what already works.\n\n"
           + facts_text(profile))
    rep = llm.structured([{"role": "system", "content": "You coach Indian YouTube creators. Clear, simple English."},
                          {"role": "user", "content": ask}], Report, temperature=0.4)
    return rep.model_dump()


def save(key: str, profile: dict) -> Path:
    d = PROFILES / key
    d.mkdir(parents=True, exist_ok=True)
    p = d / "profile.json"
    p.write_text(json.dumps(profile, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def load(key: str) -> dict | None:
    p = PROFILES / key / "profile.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ref = sys.argv[1]
    key = sys.argv[sys.argv.index("--save") + 1] if "--save" in sys.argv else None
    prof = analyse(ref)
    if prof["recent"]:
        prof["report"] = coach(prof)
    m = prof["metrics"]
    print(f"{prof['title']} ({prof['handle']}) — {prof['subscribers']:,} subs, {prof['video_count']} videos, "
          f"quota {prof['quota_units']}")
    print(json.dumps({k: m.get(k) for k in ("uploads_per_week", "median_views_per_day", "shorts_share",
                                             "median_views_per_day_shorts", "median_views_per_day_long",
                                             "best_weekdays", "best_hours")}, ensure_ascii=False))
    for k, v in prof.get("report", {}).items():
        print(f"\n{k.upper()}:", *(v if isinstance(v, list) else [v]), sep="\n  • ")
    if key:
        print("saved", save(key, prof))


if __name__ == "__main__":
    main()
