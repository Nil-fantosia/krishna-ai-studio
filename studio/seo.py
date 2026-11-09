"""SEO engine: YouTube title, description with chapters, tags, hashtags and Shorts captions.

Template-based so it costs nothing. Phase 2 can plug in a free-tier LLM (e.g. Gemini)
to write variants for A/B testing.
"""
from .utils import timestamp


def build_chapters(scenes: list[dict], starts: dict) -> list[str]:
    chapters = [(starts[s["id"]], s["chapter"]) for s in scenes if s.get("chapter")]
    if chapters and chapters[0][0] > 0:
        chapters[0] = (0, chapters[0][1])
    # YouTube needs >= 3 chapters, first at 0:00, each >= 10s apart
    clean = []
    for t, name in chapters:
        if not clean or t - clean[-1][0] >= 10:
            clean.append((t, name))
    return [f"{timestamp(t)} {name}" for t, name in clean] if len(clean) >= 3 else []


def episode_metadata(ep: dict, bible: dict, starts: dict) -> dict:
    brand = bible["brand"]
    chapters = build_chapters(ep["scenes"], starts)
    tags = list(dict.fromkeys(brand["base_tags"] + ep.get("extra_tags", [])))
    # YouTube limit: 500 characters of tags total
    while sum(len(t) + 1 for t in tags) > 480:
        tags.pop()
    description = "\n".join([
        f"🙏 {ep['title_short']} | {bible['series_title']} — एपिसोड {ep['episode']}",
        "",
        ep["summary"],
        "",
        "📖 कथा का आधार: " + ep["source"],
        "",
        "⏱️ Chapters:",
        *chapters,
        "",
        brand["cta_hi"],
        "",
        "ℹ️ यह वीडियो AI टूल्स की मदद से बनाया गया है; कथा शास्त्रों पर आधारित है।",
        "",
        " ".join(brand["hashtags"]),
    ])
    return {
        "title": ep["title"][:100],
        "description": description[:5000],
        "tags": tags,
        "category_id": "1",          # Film & Animation
        "default_language": "hi",
        "made_for_kids": False,      # set True only if content is directed at children (COPPA)
        "chapters": chapters,
    }


def short_metadata(short: dict, ep: dict, bible: dict) -> dict:
    tags = " ".join(bible["brand"]["hashtags"][:5])
    caption = (f"{short['hook']}\n\nपूरी कथा देखें: {ep['title_short']} (एपिसोड {ep['episode']}) — "
               f"चैनल पर उपलब्ध 🙏\n\n{tags} #shorts #reels")
    return {"title": short["title"][:100], "caption": caption}
