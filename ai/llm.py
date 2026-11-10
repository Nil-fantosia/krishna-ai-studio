"""Minimal client for a local LLM served by Ollama (http://localhost:11434), written from scratch.

Why from scratch: an "LLM call" is just an HTTP request with a list of chat messages. Seeing that
directly makes every framework (LangChain, LangGraph, ...) much easier to understand later.

Key ideas used here (see docs/learn/PHASE1_LLM_AND_FIRST_AGENT.md):
  * messages      — [{"role": "system"|"user"|"assistant", "content": ...}]; the system message sets
                    the model's job, user/assistant messages are the conversation so far.
  * temperature   — randomness. Low (0.2) for facts/JSON, higher (0.8) for creative ideas.
  * structured output — we pass a JSON Schema (made from a Pydantic model) as `format`; Ollama then
                    constrains generation so the reply is always valid JSON of that shape.
  * think=False   — Qwen3 can "think out loud" before answering; off = faster, cleaner JSON.
"""
from __future__ import annotations

import json
import os
import time
from typing import TypeVar

import requests
from pydantic import BaseModel, ValidationError

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
DEFAULT_MODEL = os.environ.get("STUDIO_LLM", "qwen3:8b")

T = TypeVar("T", bound=BaseModel)


class LLM:
    def __init__(self, model: str = DEFAULT_MODEL, keep_alive: str = "5m"):
        # keep_alive: how long Ollama keeps the model in GPU memory after a call. The GPU is shared
        # with image/video models, so the orchestrator will later set this to "0" (unload at once).
        self.model, self.keep_alive = model, keep_alive
        self.calls: list[dict] = []  # simple log: prompt size, time, tokens — useful for learning

    def chat(self, messages: list[dict], temperature: float = 0.7, schema: dict | None = None,
             think: bool = False) -> str:
        body = {"model": self.model, "messages": messages, "stream": False,
                "keep_alive": self.keep_alive, "options": {"temperature": temperature, "num_ctx": 8192}}
        if "qwen3" in self.model:  # only "thinking" models accept this switch
            body["think"] = think
        if schema:
            body["format"] = schema
        t = time.time()
        r = requests.post(f"{OLLAMA_URL}/api/chat", json=body, timeout=600)
        r.raise_for_status()
        data = r.json()
        self.calls.append({"seconds": round(time.time() - t, 1),
                           "prompt_tokens": data.get("prompt_eval_count"),
                           "output_tokens": data.get("eval_count")})
        return data["message"]["content"]

    def structured(self, messages: list[dict], model_cls: type[T], temperature: float = 0.4,
                   retries: int = 2) -> T:
        """Ask for JSON matching `model_cls` and return a validated Pydantic object.

        Even with constrained decoding a reply can break a rule the schema can't express
        (e.g. "exactly 5 items"), so we validate and, on failure, show the model its error and retry.
        """
        schema = model_cls.model_json_schema()
        msgs = list(messages)
        for attempt in range(retries + 1):
            raw = self.chat(msgs, temperature=temperature, schema=schema)
            try:
                return model_cls.model_validate_json(raw)
            except ValidationError as e:
                if attempt == retries:
                    raise
                msgs += [{"role": "assistant", "content": raw},
                         {"role": "user", "content": f"That JSON was invalid: {e}. Return corrected JSON only."}]
        raise RuntimeError("unreachable")

    def unload(self):
        """Free the GPU now (the image/video models need the same 8 GB)."""
        requests.post(f"{OLLAMA_URL}/api/generate", json={"model": self.model, "keep_alive": 0}, timeout=60)

    def stats(self) -> str:
        s = sum(c["seconds"] for c in self.calls)
        out = sum(c["output_tokens"] or 0 for c in self.calls)
        return f"{len(self.calls)} LLM calls, {s:.0f}s, {out} output tokens ({out / max(s, 1):.1f} tok/s)"


def ping(model: str = DEFAULT_MODEL) -> bool:
    """True if the Ollama server is up and `model` is downloaded."""
    try:
        tags = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5).json()
    except requests.RequestException:
        return False
    return any(m["name"] == model or m["name"].split(":")[0] == model for m in tags.get("models", []))


if __name__ == "__main__":
    print("ollama + model ready:", ping())
    llm = LLM()
    print(llm.chat([{"role": "user", "content": "एक वाक्य में बताइए: श्री कृष्ण कौन हैं?"}], temperature=0.3))
    print(json.dumps(llm.calls, indent=1))
