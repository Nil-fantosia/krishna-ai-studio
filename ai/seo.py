"""SEO agent — turns one finished script ("story pack") into a separate package per platform.

    python -m ai.seo output/director/<run>.json        # uses the latest trend brief if there is one

Why per platform (owner decision): each platform rewards different things.
  * YouTube Shorts  — searchable title (Hindi + 1-2 English keywords people type), description with the
                      scripture source, tags, 3 hashtags; posted at the niche's best hours.
  * Instagram Reels — caption is a mini-hook + question for comments, 3-5 hashtags, short cover text.
  * Facebook Reels  — slightly longer caption that invites sharing in family/devotional groups.
The LLM writes the creative text with REAL top titles from the Trend Scout as style examples (few-shot
from live data). Plain-code checks then enforce platform limits (title ≤ 100 chars, tags ≤ 500 chars,
hashtag counts), the source citation, and the AI-assistance disclosure line.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from pydantic import BaseModel, Field

from .llm import LLM
from .trends import latest

ROOT = Path(__file__).resolve().parents[1]
DISCLOSURE_HI = "यह वीडियो AI की सहायता से बनाया गया है; कथा मूल ग्रंथ पर आधारित है।"
DEFAULT_HOURS = {"youtube_short": [12, 19], "instagram_reel": [13, 20], "facebook_reel": [9, 21]}


class YouTubeShort(BaseModel):
    title: str = Field(description="Hindi title, max 70 characters, curiosity + 1-2 English search keywords")
    description: str = Field(description="3-4 short Hindi lines: hook, what happens, invite to subscribe")
    tags: list[str] = Field(description="10-15 search tags, Hindi and English/Hinglish, most specific first")
    hashtags: list[str] = Field(description="exactly 3 hashtags")


class InstagramReel(BaseModel):
    caption: str = Field(description="2-3 short Hindi lines: hook + a question that invites comments")
    hashtags: list[str] = Field(description="3-5 hashtags")
    cover_text: str = Field(description="Hindi text for the cover image, max 5 words")


class FacebookReel(BaseModel):
    caption: str = Field(description="3-4 Hindi lines, warm tone, asks people to share with family")
    hashtags: list[str] = Field(description="2-3 hashtags")


class Packages(BaseModel):
    youtube_short: YouTubeShort
    instagram_reel: InstagramReel
    facebook_reel: FacebookReel


def _tag(h: str) -> str:
    h = "#" + re.sub(r"[\s#]+", "", h)
    return h


def check(p: Packages) -> list[str]:
    problems = []
    yt, ig, fb = p.youtube_short, p.instagram_reel, p.facebook_reel
    if len(yt.title) > 100:
        problems.append(f"YouTube title is {len(yt.title)} chars, max 100 (aim for 70)")
    if not re.search(r"[ऀ-ॿ]", yt.title):
        problems.append("YouTube title must be mainly Hindi (Devanagari)")
    if len(",".join(yt.tags)) > 500:
        problems.append("YouTube tags exceed 500 characters in total")
    if len(yt.hashtags) != 3:
        problems.append(f"YouTube needs exactly 3 hashtags, has {len(yt.hashtags)}")
    if not 3 <= len(ig.hashtags) <= 5:
        problems.append(f"Instagram needs 3-5 hashtags, has {len(ig.hashtags)}")
    if len(ig.cover_text.split()) > 5:
        problems.append("Instagram cover text max 5 words")
    if not 2 <= len(fb.hashtags) <= 3:
        problems.append(f"Facebook needs 2-3 hashtags, has {len(fb.hashtags)}")
    return problems


def best_hours(trend: dict | None) -> dict[str, list[int]]:
    """Posting hours: the niche's best hours from the trend scan if we have them, else defaults.
    (Phase 6: the Analyst replaces this with OUR channel's own data.)"""
    hours = dict(DEFAULT_HOURS)
    if trend and trend["stats"]["best_hours_local"]:
        top = [h["hour"] for h in trend["stats"]["best_hours_local"][:2]]
        hours["youtube_short"] = sorted(top)
    return hours


class SEOAgent:
    def __init__(self, channel: str = "hi_mythology", llm: LLM | None = None):
        self.channel_key = channel
        self.llm = llm or LLM()
        self.trend = latest(channel)

    def package(self, run: dict) -> dict:
        s = run["script"]
        examples = ""
        if self.trend:
            top = sorted(self.trend["videos"], key=lambda r: -r["views_per_day"])[:12]
            examples = ("Real top titles in this niche right now (learn the style, do NOT copy):\n" +
                        "\n".join(f"- {r['title']}" for r in top) + "\nPopular keywords: " +
                        ", ".join(w for w, _ in self.trend["stats"]["top_keywords"][:15]) + "\n\n")
        story = "\n".join(f"- {sh['narration']}" for sh in s["shots"])
        ask = (f"{examples}Write the posting text for this Hindi Short on three platforms.\n"
               f"Title idea: {s['title']}\nHook: {s['hook']}\nStory:\n{story}\nLesson: {s['lesson']}\n"
               f"Source: {s['source']}\n\nRules: honest (no false claims, nothing that is not in the story), "
               "curiosity without clickbait lies, simple Hindi, every platform different.")
        msgs = [{"role": "system", "content": "You are the SEO and social media manager of a Hindi YouTube/"
                 "Instagram/Facebook channel about Hindu mythology stories."}, {"role": "user", "content": ask}]
        pk = self.llm.structured(msgs, Packages, temperature=0.6)
        for _ in range(2):
            problems = check(pk)
            if not problems:
                break
            msgs += [{"role": "assistant", "content": pk.model_dump_json()},
                     {"role": "user", "content": "Fix: " + "; ".join(problems)}]
            pk = self.llm.structured(msgs, Packages, temperature=0.4)
        # a rule the LLM keeps breaking is cheaper to enforce in code than to keep asking
        words = pk.instagram_reel.cover_text.split()
        if len(words) > 5:
            pk.instagram_reel.cover_text = " ".join(words[:5])
        out = pk.model_dump()
        # code-owned fields: the LLM never decides the citation, disclosure or #shorts
        yt = out["youtube_short"]
        yt["hashtags"] = [_tag(h) for h in yt["hashtags"]][:3]
        yt["description"] = (f"{yt['description']}\n\n📖 स्रोत: {s['source']}\n{DISCLOSURE_HI}\n\n"
                             + " ".join(yt["hashtags"] + ["#shorts"]))
        for k in ("instagram_reel", "facebook_reel"):
            out[k]["hashtags"] = [_tag(h) for h in out[k]["hashtags"]]
            out[k]["caption"] = f"{out[k]['caption']}\n\n📖 {s['source']}\n" + " ".join(out[k]["hashtags"])
        out["post_hours_local"] = best_hours(self.trend)
        out["open_problems"] = check(pk)
        return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else sorted((ROOT / "output" / "director").glob("*.json"))[-1]
    run = json.loads(path.read_text(encoding="utf-8"))
    if "script" not in run:
        raise SystemExit(f"{path.name} has no script (rejected run)")
    agent = SEOAgent(run.get("channel", "hi_mythology"))
    print(f"[seo] {path.name} | trend data: {'yes' if agent.trend else 'no (defaults)'}", flush=True)
    pk = agent.package(run)
    run["seo"] = pk
    path.write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")
    yt, ig, fb = pk["youtube_short"], pk["instagram_reel"], pk["facebook_reel"]
    print(f"\n▶ YOUTUBE SHORT  (post at {pk['post_hours_local']['youtube_short']}:00)\n  TITLE: {yt['title']}\n"
          f"  DESCRIPTION:\n    " + yt["description"].replace("\n", "\n    ") + f"\n  TAGS: {', '.join(yt['tags'])}")
    print(f"\n▶ INSTAGRAM REEL  (cover: {ig['cover_text']})\n    " + ig["caption"].replace("\n", "\n    "))
    print("\n▶ FACEBOOK REEL\n    " + fb["caption"].replace("\n", "\n    "))
    print(f"\n[seo] open problems: {pk['open_problems'] or 'none'} | {agent.llm.stats()} | saved into {path.name}")


if __name__ == "__main__":
    main()
