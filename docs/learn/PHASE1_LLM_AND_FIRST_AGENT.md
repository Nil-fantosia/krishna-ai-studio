# Phase 1 — Local LLM + first agent (Director)

Goal: learn how an LLM is called, how to force structured output, and how an "agent" is built
from plain code + LLM calls. Built 2026-11-10 on the RTX 2070 Super (8 GB).

## What was built
| File | What it is |
|---|---|
| `ai/llm.py` | ~90-line LLM client written from scratch (HTTP to Ollama). `chat()` and `structured()` |
| `ai/director.py` | Director agent: brainstorm → critic → writer → self-check, with a quality gate |
| `config/niches.json` | Niche definitions (rules, audience, viral patterns). New niche = new JSON block, no code |
| `output/director/*.json` | Every run saved: ideas, scores, script, revisions, timings (git-ignored) |

Run it:
```bash
python -m ai.llm                         # smoke test: one Hindi question
python -m ai.director                    # 8 ideas in the default niche
python -m ai.director --niche indian_history_mysteries --ideas 6
python -m ai.director --topic "a specific real story + its source"
```

## Concepts (in the order you meet them in the code)
1. **An LLM call is just an HTTP request.** `POST /api/chat` with a list of messages; the reply is text.
   Frameworks (LangChain etc.) only wrap this.
2. **Messages & roles.** `system` = permanent job description (`Director.system()`), `user` = the task,
   `assistant` = what the model said before. Sending earlier turns back is how a chat "remembers".
3. **Temperature.** 0.9 for brainstorming (variety), 0.2 for the critic (consistent judgement),
   0.4–0.6 for writing.
4. **Structured output.** A Pydantic model (`Idea`, `Score`, `ShortScript`) → JSON Schema → passed as
   `format`. Ollama constrains generation so the reply is valid JSON of that shape. Then Pydantic
   validates it; on error the model is shown the error and retries (`LLM.structured`).
5. **Agent = roles + tools + loop.** Same model, different system prompts: creative director, critic,
   writer. The *loop* is in Python: brainstorm → score → gate → write → check → revise.
6. **LLM-as-judge (critic).** A second pass that scores ideas on named criteria. Faithfulness counts
   double because a wrong scripture story can hurt the channel.
7. **Reflection loop.** `Director.check()` is plain code (length, Hindi-only narration, prompt length).
   Problems are fed back to the writer to fix. Code checks are cheap and reliable — use them wherever a
   rule can be checked without an LLM.
8. **Quality gate.** If no idea reaches faithfulness 7/10 in 2 rounds, the agent **refuses** to write.
   Better no video than a wrong one.
9. **Memory (simple).** `Director.memory()` reads topics already made so ideas don't repeat.
   Phase 2 turns this into real RAG memory.

## Results (qwen3:8b, local, ₹0)
| Test | Result |
|---|---|
| Speed | ~55 tokens/s; a full idea → script run takes 1–2 min |
| JSON reliability | 100% valid after validation/retry |
| "Who is Krishna?" | Fluent Hindi but **wrong fact** ("दशम अवतार"; Krishna is traditionally the 8th) |
| Free brainstorming | Ideas vague/invented; critic gave faithfulness ≤ 6 → gate refused (correct!) |
| Given a real topic (Bhagiratha & Ganga) | Script produced, but **invented details**, **Shiva missing**, Hindi spelling errors |

**Lesson:** the agent *architecture* works; the *knowledge* and *Hindi writing* of an 8B model are not
good enough on their own. This is the classic reason for RAG.

## What Phase 2 changes (based on these results)
1. **RAG over real texts** — public-domain English translations (e.g. Griffith's Ramayana, Ganguli's
   Mahabharata) chunked, embedded (BGE-M3) and stored in ChromaDB. The Director retrieves real passages
   and must cite them; the critic checks the script *against the passage*, not its own memory.
2. **Think in English, speak in Hindi** — plan and fact-check in English (where the model knows more),
   then a dedicated Hindi step (rewrite or IndicTrans2, MIT licence) produces the narration.
3. **Model evaluation** — run the same 5 topics through qwen3:8b vs a bigger model (e.g. qwen3:14b with
   partial CPU offload) and score them: your first "eval harness".
