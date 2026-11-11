"""Studio Assistant — the chatbot inside the dashboard (local LLM, ₹0).

Two jobs:
  1. INSTALL HELP — answers setup questions from our own docs (SETUP_GUIDE.md, README.md, docs/learn/*.md)
     using RAG: the docs are cut into small chunks, the best ones are found with BM25 (same engine as the
     scripture search), and only those are put in the prompt → grounded answers, not invented steps.
  2. CHANNEL COACH — knows the selected channel's numbers (ai/coach.py profile + report). If the user
     pastes a YouTube channel (@handle / URL / UC… id), it analyses that channel first, then answers.
Internal files (HANDOFF.md, CLAUDE.md) are deliberately NOT indexed: they contain the owner's private notes.
"""
from __future__ import annotations

import re
from pathlib import Path

from .coach import analyse, coach, facts_text, load, save
from .llm import LLM
from .rag.store import BM25, normalise

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / "SETUP_GUIDE.md", ROOT / "README.md", *sorted((ROOT / "docs" / "learn").glob("*.md"))]
CHANNEL_REF = re.compile(r"(UC[\w-]{22}|youtube\.com/[^\s]+|(?<![\w.])@[\w.\-]{3,})")

SYSTEM = """You are the assistant of an AI video studio for YouTube, Instagram and Facebook creators.
You help with two things:
1) Installing and using the studio on Windows (Python 3.12 venv, NVIDIA GPU, Ollama, Hugging Face login,
   YouTube API key in .env, OAuth client_secret.json). Use ONLY the DOCS below for steps and commands;
   if the docs don't cover it, say so instead of guessing.
2) Growing a channel. Use ONLY the CHANNEL FACTS below for numbers; never invent statistics and never
   promise earnings. Give short, practical, numbered steps.
Copy commands and file names EXACTLY as written in the DOCS — never invent links, versions or settings.
Match the user's script: if they write Hindi in English letters (Hinglish), answer in Hinglish with
English letters; if they write in English, answer in English; Devanagari only if they use Devanagari.
Keep answers under 200 words unless the user asks for detail."""
INSTALL = re.compile(r"install|setup|set up|download|ollama|python|venv|gpu|cuda|error|kaise chal|start kar", re.I)


def format_report(prof: dict) -> str:
    """Channel analysis is shown from the structured coach report (accurate, code-formatted) instead of
    letting the small model re-write it — free generation rambled and repeated itself."""
    r = prof.get("report")
    head = f"📊 {prof['title']} ({prof.get('handle') or ''}) — {prof['subscribers']:,} subscribers, {prof['video_count']} videos"
    if not r:
        return head + "\nNo public videos to analyse yet."
    block = lambda t, xs: f"\n\n{t}\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(xs, 1))  # noqa: E731
    return (head + "\n\n" + r["summary"] + block("⚠️ Problems", r["problems"]) +
            block("🎯 Next 30 days", r["actions"]) + block("💡 Video ideas", r["video_ideas"]) +
            "\n\nAsk me about any point and I'll explain how to do it.")


class Assistant:
    def __init__(self, llm: LLM | None = None):
        self.llm = llm or LLM()
        self.chunks: list[tuple[str, str]] = []
        for f in DOCS:
            if not f.exists():
                continue
            for part in re.split(r"\n(?=#{1,3} )", f.read_text(encoding="utf-8")):
                words = part.split()
                for i in range(0, max(len(words), 1), 160):  # ~160-word chunks keep prompts small
                    text = " ".join(words[i:i + 180])
                    if len(text) > 80:
                        self.chunks.append((f.name, text))
        self.bm25 = BM25([normalise(t) for _, t in self.chunks])

    def docs_for(self, question: str, k: int = 4) -> str:
        scores = self.bm25.scores(normalise(question))
        best = [i for i in scores.argsort()[::-1][:k] if scores[i] > 0]
        return "\n\n".join(f"[{self.chunks[i][0]}] {self.chunks[i][1]}" for i in best) or "(no matching docs)"

    def answer(self, channel_key: str | None, history: list[dict], question: str) -> dict:
        analysed = None
        m = CHANNEL_REF.search(question)
        if m:  # the user gave a channel → analyse it first (≈3 quota units + 1 LLM call)
            try:
                prof = analyse(m.group(1))
                if prof["recent"]:
                    prof["report"] = coach(prof, self.llm)
                key = "lead_" + re.sub(r"\W+", "_", (prof.get("handle") or prof["channel_id"]).lstrip("@"))
                save(key, prof)
                analysed, channel_key = key, key
            except (ValueError, SystemExit) as e:
                question += f"\n(Note: I could not analyse that channel: {e})"
        prof = load(channel_key) if channel_key else None
        if analysed and prof:
            return {"reply": format_report(prof), "analysed": analysed}
        facts = facts_text(prof) if prof else "(no channel selected or not analysed yet)"
        if prof and prof.get("report"):
            facts += "\nCoach summary: " + prof["report"]["summary"]
        docs = self.docs_for(question)
        if INSTALL.search(question):  # Hinglish questions miss BM25 → always give the official setup steps
            guide = (ROOT / "SETUP_GUIDE.md").read_text(encoding="utf-8")
            docs = "[SETUP_GUIDE.md]\n" + guide[:3500] + "\n\n" + docs
        context = f"DOCS:\n{docs}\n\nCHANNEL FACTS:\n{facts}"
        msgs = [{"role": "system", "content": SYSTEM + "\n\n" + context}] + history[-6:] + \
               [{"role": "user", "content": question}]
        reply = self.llm.chat(msgs, temperature=0.4)
        return {"reply": reply.strip(), "analysed": analysed}
