"""Director agent — finds a real story in a niche and writes a ready-to-produce Short script.

Phase 2 (grounded / RAG) pipeline, used when the niche has a scripture corpus:
  1. RETRIEVE   hybrid search (ai/rag/store.py) for a topic, or for random "seed themes"
  2. MINE       (English, temp 0.7) the LLM may only propose stories that are IN the passage and must
                copy an exact quote from it as evidence
  3. GROUND     (plain code) evidence quote must really occur in the passage → hallucinated ideas dropped
  4. CRITIC     (temp 0.2) scores each idea *against its passage*; faithfulness counts double
  5. GATE       best idea needs faithfulness ≥ 7, else no script is written
  6. WRITE      (English, temp 0.5) script from the passage + neighbouring passages
  7. LOCALISE   (temp 0.3) separate step: English → simple spoken Hindi (channel language)
  8. CHECK      (plain code) length / language / prompt rules; problems go back for revision
Niches without a corpus fall back to Phase 1 behaviour (brainstorm from model memory, strict gate).

Usage:
    python -m ai.director                                  # channel hi_mythology, random seed themes
    python -m ai.director --topic "Shiva catches Ganga in his hair"
    python -m ai.director --channel hi_mythology --passages 4
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

from pydantic import BaseModel, Field

from .llm import LLM, ping

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "director"
CHARS_PER_SEC = {"hi": 13.0, "en": 15.0}   # TTS speaking speed estimate per language
TARGET_SECONDS = (40, 60)                   # Shorts / Reels sweet spot
EN_WORDS = (70, 115)                        # English words before translation (see check_english)
MIN_FAITHFUL = 7
MAX_ROUNDS = 2


# ---------- data models (the contract between steps; also JSON Schemas for the LLM) ----------

class Idea(BaseModel):
    title: str = Field(description="catchy English working title, max 60 characters")
    hook: str = Field(description="first spoken line in English: a question or surprising fact, max 15 words")
    story: str = Field(description="2-3 sentence English summary of the story exactly as the passage tells it")
    evidence: str = Field(description="an EXACT quote copied word for word from the passage, 8-30 words, "
                                      "that proves this story is in the text")
    why_viral: str = Field(description="one sentence: which viral pattern this uses")
    chunk_id: str = ""   # filled by code, not by the LLM
    cite: str = ""


class IdeaList(BaseModel):
    ideas: list[Idea]


class Score(BaseModel):
    index: int = Field(description="0-based index of the idea")
    hook: int = Field(ge=1, le=10, description="will the first 2 seconds stop the scroll?")
    freshness: int = Field(ge=1, le=10, description="lesser-known / surprising for this audience?")
    emotion: int = Field(ge=1, le=10, description="strength of emotion: devotion, shock, sacrifice")
    faithfulness: int = Field(ge=1, le=10, description="does the summary match the passage, nothing invented?")
    visual: int = Field(ge=1, le=10, description="easy to show with a few animated images?")
    family_safe: bool = Field(description="false if the story's core is desire, sexuality or adult themes")
    reason: str = Field(description="one short English sentence")

    @property
    def total(self) -> int:  # faithfulness counts double: a wrong story can hurt the channel
        return self.hook + self.freshness + self.emotion + 2 * self.faithfulness + self.visual


class Scores(BaseModel):
    scores: list[Score]


class Shot(BaseModel):
    visual: str = Field(description="English image prompt, max 25 words, describe the scene, no text")
    narration: str = Field(description="narration for this shot, 1-2 short sentences")


class ShortScript(BaseModel):
    title: str
    hook: str = Field(description="big on-screen hook text, max 8 words")
    shots: list[Shot] = Field(description="8 to 10 shots")
    lesson: str = Field(description="one-line moral or twist, spoken at the end")
    hashtags: list[str] = Field(description="8-12 hashtags")
    source: str = ""


class FactError(BaseModel):
    shot: int = Field(description="1-based shot number (0 = title/hook/lesson)")
    claim: str = Field(description="the statement, quoted from the script")
    verdict: str = Field(description="'correct' if the passage supports it (or it is a fair simplification), "
                                     "'wrong' only if it contradicts the passage or invents a fact")
    correction: str = Field(description="if wrong: what the SOURCE PASSAGE actually says; else empty")


class FactCheck(BaseModel):
    checks: list[FactError] = Field(description="one entry per numbered line of the script")


class LocalText(BaseModel):
    """Only the spoken/on-screen text goes to the translator — visual prompts stay English."""
    title: str
    hook: str
    narrations: list[str]
    lesson: str
    hashtags: list[str]


# ---------- helpers ----------

class Lines(BaseModel):
    lines: list[str]


def postedit(llm: LLM, english: list[str], hindi: list[str], system: dict) -> list[str]:
    """'Translate, then post-edit': a fluent MT draft (IndicTrans2) is corrected by the LLM, which only
    swaps wrong mythology terms using our glossary — it must not rewrite good grammar."""
    g = json.loads((ROOT / "config" / "glossary_hi.json").read_text(encoding="utf-8"))
    if not english:
        return hindi
    pairs = "\n".join(f"{i + 1}. EN: {e}\n   HI: {h}" for i, (e, h) in enumerate(zip(english, hindi)))
    ask = ("Below are English lines and their Hindi machine translations. The Hindi grammar is good. "
           "Fix ONLY wrong or English-looking words for mythology terms, using this glossary; keep every "
           "other word exactly as it is. Return the same number of lines.\nGlossary: " +
           "; ".join(f"{k} = {v}" for k, v in g["glossary"].items()) + f"\n\n{pairs}")
    fixed = llm.structured([system, {"role": "user", "content": ask}], Lines, temperature=0.1).lines
    if len(fixed) != len(hindi):
        return hindi  # never lose lines: fall back to the MT draft
    # Guard (plain code): accept an edited line only if every NEW word is a glossary term (or its
    # inflection). Anything else means the LLM "improved" good grammar or broke a word → keep MT line.
    stems = {w[:3] for v in g["glossary"].values() for w in v.split() if len(w) >= 2}
    out = []
    for mt_line, ed_line in zip(hindi, fixed):
        new_words = set(ed_line.replace("।", " ").split()) - set(mt_line.replace("।", " ").split())
        ok = all(w[:3] in stems for w in new_words)
        out.append(ed_line if ok else mt_line)
    return out


def translate(llm: LLM, src: LocalText, language_name: str, system: dict, feedback: str = "",
              glossary: bool = True) -> LocalText:
    """The production translation step (also measured by ai/eval/hindi_eval.py).

    glossary=True adds domain terms + few-shot style examples from config/glossary_hi.json
    (prompt engineering; its effect is measured by the eval, not assumed).
    """
    ask = (f"Translate this video script into simple, natural spoken {language_name} that "
           "a 10-year-old understands. Keep the meaning exactly; do not add events. Write names the way "
           "Hindi speakers say them (राम, सीता, भगीरथ, शिव). Keep the same number of narrations. "
           "Hashtags: mix of Hindi and English.")
    if glossary and language_name.lower().startswith("hindi"):
        g = json.loads((ROOT / "config" / "glossary_hi.json").read_text(encoding="utf-8"))
        ask += ("\nUse these Hindi words for these terms:\n" +
                "; ".join(f"{k} = {v}" for k, v in g["glossary"].items()) +
                "\nMatch the style of these examples (storyteller voice, short sentences, '...' pauses):\n" +
                "\n".join(f"EN: {e}\nHI: {h}" for e, h in g["examples"]))
    ask += (f"\nAlso fix: {feedback}" if feedback else "") + f"\n\n{src.model_dump_json(indent=1)}"
    return llm.structured([system, {"role": "user", "content": ask}], LocalText, temperature=0.3)


def _norm(s: str) -> list[str]:
    from .rag.store import normalise
    return normalise(s)


def grounded(evidence: str, passage: str, min_overlap: float = 0.8) -> bool:
    """Plain-code hallucination filter: are (almost) all evidence words in the passage, in order?"""
    ev, ps = _norm(evidence), _norm(passage)
    if len(ev) < 4:
        return False
    if " ".join(ev) in " ".join(ps):
        return True
    # in-order match that tolerates small copying slips: a missing word is skipped, not fatal
    best = 0
    for start in (i for i, p in enumerate(ps) if p == ev[0] or p == ev[1]):
        pos, hits = start, 0
        for w in ev:
            j = next((k for k in range(pos, min(pos + 6, len(ps))) if ps[k] == w), None)
            if j is not None:
                hits, pos = hits + 1, j + 1
        best = max(best, hits)
    return best / len(ev) >= min_overlap


# ---------- the agent ----------

class Director:
    def __init__(self, channel: str = "hi_mythology", llm: LLM | None = None):
        channels = json.loads((ROOT / "config" / "channels.json").read_text(encoding="utf-8"))
        niches = json.loads((ROOT / "config" / "niches.json").read_text(encoding="utf-8"))
        if channel not in channels or channel.startswith("_"):
            raise SystemExit(f"unknown channel '{channel}'. Known: {[k for k in channels if not k.startswith('_')]}")
        self.channel_key, self.channel = channel, channels[channel]
        self.niche_key, self.niche = self.channel["niche"], niches[self.channel["niche"]]
        self.lang = self.channel["language"]
        self.llm = llm or LLM()
        self.store = None
        if self.niche.get("corpus"):
            from .rag.store import ScriptureStore
            self.store = ScriptureStore()

    def system(self, role: str, language: str = "English") -> dict:
        n = self.niche
        return {"role": "system", "content": (
            f"You are the {role} of a faceless YouTube/Instagram channel.\n"
            f"Niche: {n['name']}. Audience: {self.channel['audience']}.\nWrite in: {language}.\n"
            f"Visual style: {n['style']}.\nRules:\n- " + "\n- ".join(n["rules"]) + "\n"
            "What goes viral in this niche:\n- " + "\n- ".join(n["viral_patterns"]))}

    def memory(self) -> tuple[list[str], set[str]]:
        """(titles already made, chunk ids already used) so we never repeat a story."""
        titles, used = [], set()
        for f in (ROOT / "episodes").glob("ep*_screenplay.json"):
            sp = json.loads(f.read_text(encoding="utf-8"))
            titles.append(sp.get("title_short", sp["title"]))
        for f in OUT.glob("*.json"):
            run = json.loads(f.read_text(encoding="utf-8"))
            if "script" in run:
                titles.append(run["script"]["title"])
                used.add(run.get("chosen", {}).get("chunk_id", ""))
        return titles, used

    # --- steps 1-3: retrieve, mine, ground ---
    def topic_queries(self, n: int) -> list[str]:
        """Explore vs exploit: mostly topics that are trending NOW (Trend Scout brief), plus one random
        evergreen theme so we keep discovering new winners instead of only copying the crowd."""
        from .trends import latest
        trend = latest(self.channel_key)
        k = min(n, 4)
        if not trend:
            return random.sample(self.niche["seed_queries"], k=k)
        trending = trend["brief"]["seed_queries"]
        picked = random.sample(trending, k=min(k - 1, len(trending)))
        print(f"[director] trend-driven topics (scan {trend['scanned_at'][:10]}) + 1 explore topic", flush=True)
        return picked + random.sample(self.niche["seed_queries"], k=1)

    def find_passages(self, topic: str | None, n: int) -> list[dict]:
        _, used = self.memory()
        queries = [topic] if topic else self.topic_queries(n)
        found, seen = [], set()
        for q in queries:
            for c in self.store.search(q, k=n if topic else 2, sources=self.niche["corpus"]):
                if c["id"] not in seen and c["id"] not in used:
                    seen.add(c["id"])
                    found.append(c | {"query": q})
        return found[:n]

    def mine(self, passage: dict) -> list[Idea]:
        context = self.store.neighbours(passage)
        ask = ("Read this passage from an ancient Indian text. Find at most 2 stories or moments IN THIS "
               "PASSAGE that would make a gripping 45-60 second vertical video. Only use what the passage "
               "says. For each, copy an exact quote from the passage as evidence. If nothing in the passage "
               f"is a good story, return an empty list.\n\nSOURCE: {passage['cite']}\nPASSAGE:\n{context}")
        ideas = self.llm.structured([self.system("story researcher"), {"role": "user", "content": ask}],
                                    IdeaList, temperature=0.7).ideas[:2]
        out = []
        for idea in ideas:
            ok = grounded(idea.evidence, context)
            print(f"   {'✓' if ok else '✗ dropped (quote not in passage)'}  {idea.title}", flush=True)
            if ok:
                out.append(idea.model_copy(update={"chunk_id": passage["id"], "cite": passage["cite"]}))
        return out

    # --- step 4: critic ---
    def critique(self, ideas: list[Idea], passages: dict[str, dict]) -> list[Score]:
        listing = "\n\n".join(
            f"[{i}] {x.title}\nSummary: {x.story}\nHook: {x.hook}\nPASSAGE ({x.cite}): "
            f"{passages[x.chunk_id]['text'][:1200]}" for i, x in enumerate(ideas))
        ask = ("Act as a strict critic. Score EVERY idea from 1 to 10 on each criterion. Faithfulness: compare "
               "the summary with its passage — anything not in the passage lowers the score. Be harsh on "
               f"freshness for the most famous stories told the usual way.\n\n{listing}")
        scores = self.llm.structured([self.system("critic"), {"role": "user", "content": ask}],
                                     Scores, temperature=0.2).scores
        for s in scores:
            if not s.family_safe:
                print(f"   ✗ not family-safe: {ideas[s.index].title if 0 <= s.index < len(ideas) else s.index}")
        return sorted((s for s in scores if 0 <= s.index < len(ideas) and s.family_safe), key=lambda s: -s.total)

    # --- steps 6-8: write, localise, check ---
    ARCHAIC = re.compile(r"\b(thou|thee|thy|thine|hast|hath|didst|dost|art|wherefore|whence|ye|"
                         r"unto|o\s+bull|faggots?)\b", re.I)

    def check_english(self, en: ShortScript) -> list[str]:
        """The translator copies style 1:1, so old-fashioned English must be fixed before translating."""
        problems = []
        bad = sorted({m.group(0).lower() for s in en.shots for m in self.ARCHAIC.finditer(s.narration)})
        if bad:
            problems.append(f"narration uses old-fashioned words {bad}; retell in plain modern English")
        # Length is fixed HERE, in English, with an exact number: small models ignore "make it shorter".
        # ~6.3 Hindi characters per English word → 75-105 words ≈ 40-60 s of Hindi speech incl. pauses.
        words = sum(len(s.narration.split()) for s in en.shots) + len(en.lesson.split())
        lo, hi = EN_WORDS
        if not lo <= words <= hi:
            per_shot = (lo + hi) // 2 // max(len(en.shots), 1)
            problems.append(f"narration has {words} words in total, it MUST be {lo}-{hi}: rewrite every shot's "
                            f"narration as ONE sentence of about {per_shot} words")
        return problems

    def check(self, script: ShortScript) -> list[str]:
        problems = []
        if len(script.hook.split()) > 12 or re.search(r"(.)\1{5,}", script.hook):
            problems.append("hook must be a short question (max 8-10 words)")
        if not 8 <= len(script.shots) <= 10:
            problems.append(f"needs 8-10 shots, has {len(script.shots)}")
        spoken = "".join(s.narration for s in script.shots) + script.lesson
        secs = len(spoken) / CHARS_PER_SEC[self.lang] + 0.7 * len(script.shots)
        if not TARGET_SECONDS[0] <= secs <= TARGET_SECONDS[1]:
            problems.append(f"spoken length ~{secs:.0f}s, must be {TARGET_SECONDS[0]}-{TARGET_SECONDS[1]}s "
                            f"(~{len(spoken)} characters now; make narration "
                            f"{'shorter' if secs > TARGET_SECONDS[1] else 'longer'})")
        if self.lang == "hi" and any(re.search(r"[a-zA-Z]{3,}", s.narration) for s in script.shots):
            problems.append("narration must be pure Hindi (Devanagari), no English words")
        if any(re.search(r"[ऀ-ॿ]", s.visual) or len(s.visual.split()) > 30 for s in script.shots):
            problems.append("each visual prompt must be English only and max 25 words")
        return problems

    def write_english(self, idea: Idea) -> ShortScript:
        context = self.store.neighbours(self.store_chunk(idea.chunk_id), 1, 2) if self.store else idea.story
        msgs = [self.system("script writer"), {"role": "user", "content": (
            "Write a vertical video script (9:16, 45-60 seconds) that retells this story faithfully. "
            "Use ONLY events from the source passage; you may simplify, never invent.\n"
            f"Title: {idea.title}\nHook: {idea.hook}\nStory: {idea.story}\nSource: {idea.cite}\n"
            f"SOURCE PASSAGE:\n{context}\n\n"
            "Rules: shot 1 narration starts with the hook; 8-10 shots; each narration ONE short, simple "
            f"sentence ({EN_WORDS[0]}-{EN_WORDS[1]} words in total for all narrations + lesson); visual prompts describe one clear scene each; "
            "end with a one-line lesson.\n"
            "LANGUAGE: the source is an old 19th-century translation. RETELL it in plain modern English a "
            "child understands — never copy its old wording (no thee/thou/hast/art/didst/wherefore, no "
            "odd epithets like 'bull among men'). Use characters' names often so their gender is clear. "
            "The hook must be a simple question about the story.")}]
        return self.llm.structured(msgs, ShortScript, temperature=0.5)

    def fact_check(self, en: ShortScript, chunk_id: str) -> list[FactError]:
        """Verification agent: checks the FINISHED script, shot by shot, against the source passage.
        (The critic only judged the idea; writers can still swap names or invent details.)"""
        context = self.store.neighbours(self.store_chunk(chunk_id), 1, 2)
        lines = "\n".join(f"{i}. {s.narration}" for i, s in enumerate(en.shots, 1))
        ask = ("You are a strict fact-checker. For EVERY numbered line of the script give a verdict against "
               "the SOURCE PASSAGE: 'wrong' only for wrong names (who did what, who loved whom, whose son), "
               "wrong events or invented facts; otherwise 'correct'. Simplifying is fine.\n\n"
               f"SOURCE PASSAGE ({en.source}):\n{context}\n\nSCRIPT:\n0. {en.title} | {en.hook} | {en.lesson}\n"
               f"{lines}")
        checks = self.llm.structured([self.system("fact-checker"), {"role": "user", "content": ask}],
                                     FactCheck, temperature=0.1).checks
        # Act only on explicit 'wrong' verdicts with a real correction — an LLM judge without a verdict
        # field listed every line as an "error" and wrote "this is accurate" as the correction.
        return [c for c in checks if c.verdict.strip().lower().startswith("wrong")
                and c.correction and "accurate" not in c.correction.lower()]

    def store_chunk(self, chunk_id: str) -> dict:
        return next(c for c in self.store.chunks if c["id"] == chunk_id)

    def localise(self, en: ShortScript, feedback: str = "") -> ShortScript:
        if self.lang == "en":
            return en
        engine = self.channel.get("translator", "llm")
        if engine.startswith("indictrans2"):  # winner of ai/eval/hindi_eval.py
            from .mt import IndicTrans2
            texts = [en.title, en.hook, *[s.narration for s in en.shots], en.lesson]
            self.llm.unload()  # 8 GB GPU: free the LLM before loading the translator
            mt = IndicTrans2(engine.split("+")[0])
            hi = mt.translate(texts, self.lang)
            mt.unload()
            if engine.endswith("+postedit"):
                hi = postedit(self.llm, texts, hi, self.system("translation editor", self.channel["language_name"]))
            # MT models sometimes get stuck repeating a character ("हो.........") → clean in code
            hi = [re.sub(r"([.।!?,…-])\1{3,}", r"\1\1\1", h).strip() for h in hi]
            title, hook, *narr, lesson = hi
            shots = [Shot(visual=s.visual, narration=narr[i]) for i, s in enumerate(en.shots)]
            return ShortScript(title=title, hook=hook, shots=shots, lesson=lesson,
                               hashtags=en.hashtags, source=en.source)  # Hindi hashtags: SEO agent (Phase 3)
        src = LocalText(title=en.title, hook=en.hook, narrations=[s.narration for s in en.shots],
                        lesson=en.lesson, hashtags=en.hashtags)
        loc = translate(self.llm, src, self.channel["language_name"],
                        self.system("translator", self.channel["language_name"]), feedback)
        shots = [Shot(visual=s.visual, narration=loc.narrations[i] if i < len(loc.narrations) else s.narration)
                 for i, s in enumerate(en.shots)]
        return ShortScript(title=loc.title, hook=loc.hook, shots=shots, lesson=loc.lesson,
                           hashtags=loc.hashtags, source=en.source)

    # --- the loop ---
    def run(self, n_passages: int = 4, topic: str | None = None) -> Path:
        t = time.time()
        OUT.mkdir(parents=True, exist_ok=True)
        out = OUT / f"{time.strftime('%Y%m%d_%H%M%S')}_{self.channel_key}.json"
        if not self.store:
            raise SystemExit("this niche has no corpus yet — add one in config/corpus.json")
        ideas, passages, scores = [], {}, []
        for rnd in range(1, MAX_ROUNDS + 1):
            print(f"[director] round {rnd} | retrieving passages "
                  f"{'for: ' + topic if topic else 'for random seed themes'}…", flush=True)
            found = self.find_passages(topic if rnd == 1 else None, n_passages)
            for p in found:
                passages[p["id"]] = p
                print(f" • {p['cite']}  (query: {p['query']})", flush=True)
                ideas += self.mine(p)
            if not ideas:
                continue
            print(f"[director] critic scoring {len(ideas)} grounded ideas…", flush=True)
            scores = self.critique(ideas, passages)
            for s in scores:
                print(f"   {s.total:>3} (faithful {s.faithfulness})  {ideas[s.index].title}  — {s.reason}")
            if scores and scores[0].faithfulness >= MIN_FAITHFUL:
                break
        if not scores or scores[0].faithfulness < MIN_FAITHFUL:
            out.write_text(json.dumps({"channel": self.channel_key, "rejected": True,
                                       "ideas": [i.model_dump() for i in ideas]}, ensure_ascii=False, indent=2),
                           encoding="utf-8")
            print(f"[director] no idea passed the faithfulness gate. {self.llm.stats()}")
            return out
        best = ideas[scores[0].index]
        print(f"[director] writing (English first): {best.title}\n           source: {best.cite}", flush=True)
        en = self.write_english(best)
        en.source = best.cite
        revisions = []
        facts: list[FactError] = []
        for rnd in range(3):  # fix the English before translating — cheaper than fixing the Hindi
            problems = self.check_english(en)
            if rnd < 2:  # fact-check (an LLM call) on the first two rounds only
                facts = self.fact_check(en, best.chunk_id)
                problems += [f"shot {f.shot}: '{f.claim}' is wrong — source says: {f.correction}" for f in facts]
                for f in facts:
                    print(f"[fact-check] ✗ shot {f.shot}: {f.claim}  →  {f.correction}", flush=True)
            if not problems:
                break
            revisions.append("; ".join(problems))
            print(f"[director] revising English: {revisions[-1]}", flush=True)
            en = self.llm.structured([self.system("script writer"), {"role": "user", "content":
                                      "Revise this script to fix: " + "; ".join(problems) +
                                      "\n" + en.model_dump_json()}], ShortScript, temperature=0.4)
            en.source = best.cite
        script = self.localise(en)
        for _ in range(2):
            problems = self.check(script)
            if not problems:
                break
            revisions.append("; ".join(problems))
            print(f"[director] revising: {revisions[-1]}", flush=True)
            if any("length" in p or "shots" in p for p in problems):
                en = self.llm.structured([self.system("script writer"), {"role": "user", "content":
                                          "Revise this script to fix: " + "; ".join(problems) +
                                          "\n" + en.model_dump_json()}], ShortScript, temperature=0.4)
                en.source = best.cite
            script = self.localise(en, "; ".join(problems))
        problems = self.check(script)
        out.write_text(json.dumps({
            "channel": self.channel_key, "topic": topic, "model": self.llm.model,
            "passages": [{k: p[k] for k in ("id", "cite", "query")} for p in passages.values()],
            "ideas": [i.model_dump() for i in ideas],
            "scores": [s.model_dump() | {"total": s.total} for s in scores],
            "chosen": best.model_dump(), "script_en": en.model_dump(), "script": script.model_dump(),
            "revisions": revisions, "open_problems": problems, "llm": self.llm.calls,
            "seconds": round(time.time() - t)}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n=== {script.title} ===\nHOOK: {script.hook}\nSOURCE: {script.source}\n"
              f"EVIDENCE: \"{best.evidence}\"")
        for i, (s, e) in enumerate(zip(script.shots, en.shots), 1):
            print(f"\n{i}. [{s.visual}]\n   {s.narration}" + (f"\n   ({e.narration})" if self.lang != "en" else ""))
        print(f"\nसीख: {script.lesson}\n{' '.join(script.hashtags)}")
        print(f"\n[director] revisions: {len(revisions)} | open problems: {problems or 'none'}")
        print(f"[director] {self.llm.stats()} | saved {out}")
        return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="hi_mythology")
    ap.add_argument("--topic", default=None)
    ap.add_argument("--passages", type=int, default=4)
    args = ap.parse_args()
    if not ping():
        raise SystemExit("Ollama is not running or qwen3:8b is not downloaded. Run: ollama pull qwen3:8b")
    Director(args.channel).run(args.passages, args.topic)


if __name__ == "__main__":
    main()
