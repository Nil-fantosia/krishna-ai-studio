"""Search the scripture index — three retrievers written from scratch.

    python -m ai.rag.store "Shiva catches Ganga in his hair"      # try a query

1. VECTOR search (semantic): embed the query with bge-m3, cosine similarity with every chunk vector.
   Finds meaning even with different words ("river goddess falls from sky" → Ganga's descent).
2. BM25 (keyword): classic search-engine scoring. Rewards chunks containing the rare query words
   (names like "Bhagiratha", "Putana"), which embeddings sometimes blur.
3. HYBRID with Reciprocal Rank Fusion (RRF): score = Σ 1 / (60 + rank) over both result lists.
   Uses only ranks, so the two very different score scales never need to be compared.
Names are normalised (Rámáyan → ramayan, Parāçara → paracara) so English spellings still match.
"""
from __future__ import annotations

import json
import math
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import numpy as np
import requests

from ..llm import OLLAMA_URL
from .ingest import EMBED_MODEL, INDEX

STOP = set("the a an and or of to in on at by for with from as is was were be been his her their him "
           "them he she it its they this that these those who whom which what when where then than thus "
           "so not no but all any has have had do did shall will would may might o thee thou thy ye i my "
           "me we our us you your said unto upon".split())


def normalise(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return [w for w in re.findall(r"[a-z]+", text) if w not in STOP and len(w) > 1]


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(d) for d in docs]
        self.len = np.array([len(d) for d in docs], dtype=np.float32)
        self.avg = float(self.len.mean())
        df = Counter(w for d in self.tf for w in d)
        n = len(docs)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}

    def scores(self, query: list[str]) -> np.ndarray:
        s = np.zeros(len(self.tf), dtype=np.float32)
        norm = self.k1 * (1 - self.b + self.b * self.len / self.avg)
        for w in set(query):
            idf = self.idf.get(w)
            if idf is None:
                continue
            f = np.array([tf.get(w, 0) for tf in self.tf], dtype=np.float32)
            s += idf * f * (self.k1 + 1) / (f + norm)
        return s


class ScriptureStore:
    def __init__(self, index_dir: Path = INDEX):
        if not (index_dir / "vectors.npy").exists():
            raise SystemExit("RAG index missing. Build it: python -m ai.rag.ingest --download")
        self.chunks = [json.loads(l) for l in open(index_dir / "chunks.jsonl", encoding="utf-8")]
        self.vecs = np.load(index_dir / "vectors.npy")
        self.bm25 = BM25([normalise(c["text"] + " " + c["chapter_title"]) for c in self.chunks])

    def embed_query(self, q: str) -> np.ndarray:
        r = requests.post(f"{OLLAMA_URL}/api/embed", json={"model": EMBED_MODEL, "input": [q]}, timeout=120)
        r.raise_for_status()
        v = np.asarray(r.json()["embeddings"][0], dtype=np.float32)
        return v / np.linalg.norm(v)

    def _mask(self, sources: list[str] | None) -> np.ndarray:
        if not sources:
            return np.ones(len(self.chunks), dtype=bool)
        return np.array([c["source"] in sources for c in self.chunks])

    def vector(self, q: str, k: int = 10, sources: list[str] | None = None) -> list[tuple[int, float]]:
        sims = self.vecs @ self.embed_query(q)
        sims[~self._mask(sources)] = -1
        top = np.argsort(-sims)[:k]
        return [(int(i), float(sims[i])) for i in top]

    def keyword(self, q: str, k: int = 10, sources: list[str] | None = None) -> list[tuple[int, float]]:
        s = self.bm25.scores(normalise(q))
        s[~self._mask(sources)] = -1
        top = np.argsort(-s)[:k]
        return [(int(i), float(s[i])) for i in top if s[i] > 0]

    def search(self, q: str, k: int = 5, sources: list[str] | None = None, pool: int = 30) -> list[dict]:
        """Hybrid search with Reciprocal Rank Fusion. Returns chunk dicts with a 'score' field."""
        fused: dict[int, float] = {}
        for results in (self.vector(q, pool, sources), self.keyword(q, pool, sources)):
            for rank, (i, _) in enumerate(results):
                fused[i] = fused.get(i, 0.0) + 1.0 / (60 + rank)
        best = sorted(fused, key=lambda i: -fused[i])[:k]
        return [self.chunks[i] | {"score": round(fused[i], 4)} for i in best]

    def neighbours(self, chunk: dict, before: int = 1, after: int = 1) -> str:
        """Text of a chunk plus its neighbours in the same chapter — more context for the writer."""
        src, b, ch, k = chunk["id"].split(":")
        parts = []
        for j in range(int(k) - before, int(k) + after + 1):
            cid = f"{src}:{b}:{ch}:{j}"
            hit = next((c for c in self.chunks if c["id"] == cid), None)
            if hit:
                parts.append(hit["text"])
        return " ".join(parts)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    q = " ".join(sys.argv[1:]) or "Shiva catches Ganga in his hair"
    st = ScriptureStore()
    for name, fn in (("VECTOR", st.vector), ("BM25", st.keyword)):
        print(f"\n--- {name} ---")
        for i, s in fn(q, 3):
            print(f"{s:7.3f}  {st.chunks[i]['cite']}")
    print("\n--- HYBRID (RRF) ---")
    for c in st.search(q, 5):
        print(f"{c['score']:.4f}  {c['cite']}\n         {c['text'][:160]}…")


if __name__ == "__main__":
    main()
