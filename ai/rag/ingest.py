"""Build the RAG index: texts → chapters → chunks → embeddings.

    python -m ai.rag.ingest --download      # first time: fetch texts from Project Gutenberg
    python -m ai.rag.ingest                 # (re)build data/rag/ from data/corpus/raw/

Steps (each one is a classic RAG design decision — see docs/learn/PHASE2_RAG.md):
  1. CLEAN    keep only the book between Gutenberg's START/END markers, drop footnote marks like [12]
  2. SPLIT    walk the text line by line; regexes from config/corpus.json detect book and chapter
              headings, so every piece of text knows exactly where it came from (→ citations)
  3. CHUNK    cut each chapter into ~280-word windows with 40 words of overlap, so a story that
              crosses a chunk border is still found
  4. EMBED    turn every chunk into a 1024-number vector with bge-m3 (via Ollama) — texts with
              similar meaning get similar vectors
  5. SAVE     data/rag/chunks.jsonl (text + metadata) and data/rag/vectors.npy (float32 matrix)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import requests

from ..llm import OLLAMA_URL

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "corpus" / "raw"
INDEX = ROOT / "data" / "rag"
EMBED_MODEL = "bge-m3"
CHUNK_WORDS, OVERLAP_WORDS, MIN_CHAPTER_WORDS = 280, 40, 60

ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def roman(s: str) -> int:
    total, prev = 0, 0
    for ch in reversed(s.upper()):
        v = ROMAN[ch]
        total, prev = (total - v, prev) if v < prev else (total + v, v)
    return total


def download(cfg: dict):
    RAW.mkdir(parents=True, exist_ok=True)
    for src in cfg["sources"]:
        for f in src["files"]:
            gid = f["gutenberg"]
            out = RAW / f"pg{gid}.txt"
            if out.exists():
                continue
            url = f"https://www.gutenberg.org/cache/epub/{gid}/pg{gid}.txt"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (research script)"})
            out.write_bytes(urllib.request.urlopen(req, timeout=120).read())
            print(f"downloaded {out.name} ({out.stat().st_size // 1024} KB)")
            time.sleep(2)  # be polite to Gutenberg


def clean(text: str) -> list[str]:
    text = text.replace("\r\n", "\n")
    start = text.find("*** START OF")
    end = text.find("*** END OF")
    body = text[text.find("\n", start) + 1:end] if start >= 0 and end > 0 else text
    body = re.sub(r"\[\d+\]|\(\d+\)", "", body)  # footnote / note markers
    return body.split("\n")


def split_chapters(src: dict) -> list[dict]:
    """Return [{book_no, chapter_no, chapter_title, text}] for one source."""
    chap_re = re.compile(src["chapter_re"])
    book_re = re.compile(src["book_re"]) if src.get("book_re") else None
    chapters, cur, book = [], None, 0
    for f in src["files"]:
        for line in clean((RAW / f"pg{f['gutenberg']}.txt").read_text(encoding="utf-8")):
            s = line.rstrip()
            if book_re and (m := book_re.match(s)):
                book = int(m.group(1))
                continue
            if m := chap_re.match(s):
                n = roman(m.group(1))
                if src["book_from"] == "reset" and n == 1:
                    book += 1  # chapter numbering restarted → next book
                cur = {"book_no": book, "chapter_no": n,
                       "chapter_title": (m.group(2).strip() if m.lastindex and m.lastindex > 1 else ""),
                       "lines": []}
                chapters.append(cur)
                continue
            if cur is not None:
                cur["lines"].append(s.strip())
    out = []
    for c in chapters:
        text = re.sub(r"\s+", " ", " ".join(c.pop("lines"))).strip()
        if len(text.split()) >= MIN_CHAPTER_WORDS and 1 <= c["book_no"] <= len(src["books"]):
            out.append(c | {"text": text})
    return out


def chunk(words: list[str]) -> list[str]:
    step = CHUNK_WORDS - OVERLAP_WORDS
    pieces = []
    for i in range(0, max(len(words) - OVERLAP_WORDS, 1), step):
        pieces.append(" ".join(words[i:i + CHUNK_WORDS]))
    return pieces


def build_chunks(cfg: dict) -> list[dict]:
    chunks = []
    for src in cfg["sources"]:
        chs = split_chapters(src)
        for c in chs:
            book = src["books"][c["book_no"] - 1]
            cite = f"{src['title'].split(' (')[0]}, {book}, {src['chapter_word']} {c['chapter_no']}"
            if c["chapter_title"]:
                cite += f" ({c['chapter_title']})"
            for k, piece in enumerate(chunk(c["text"].split())):
                chunks.append({"id": f"{src['id']}:{c['book_no']}:{c['chapter_no']}:{k}", "source": src["id"],
                               "book": book, "book_no": c["book_no"], "chapter": c["chapter_no"],
                               "chapter_title": c["chapter_title"], "cite": cite, "text": piece})
        print(f"  {src['id']}: {len(chs)} chapters → {sum(1 for x in chunks if x['source'] == src['id'])} chunks")
    return chunks


def embed(texts: list[str], batch: int = 32) -> np.ndarray:
    vecs, t = [], time.time()
    for i in range(0, len(texts), batch):
        r = requests.post(f"{OLLAMA_URL}/api/embed",
                          json={"model": EMBED_MODEL, "input": texts[i:i + batch], "keep_alive": "2m"},
                          timeout=600)
        r.raise_for_status()
        vecs += r.json()["embeddings"]
        if (i // batch) % 20 == 0:
            done = i + batch
            print(f"  embedded {min(done, len(texts))}/{len(texts)} "
                  f"({done / max(time.time() - t, 1e-6):.0f} chunks/s)", flush=True)
    m = np.asarray(vecs, dtype=np.float32)
    return m / np.linalg.norm(m, axis=1, keepdims=True)  # unit length → cosine = dot product


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--no-embed", action="store_true", help="only build and inspect chunks")
    args = ap.parse_args()
    cfg = json.loads((ROOT / "config" / "corpus.json").read_text(encoding="utf-8"))
    if args.download:
        download(cfg)
    print("splitting and chunking…")
    chunks = build_chunks(cfg)
    INDEX.mkdir(parents=True, exist_ok=True)
    with open(INDEX / "chunks.jsonl", "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"{len(chunks)} chunks, {sum(len(c['text'].split()) for c in chunks):,} words → {INDEX / 'chunks.jsonl'}")
    if args.no_embed:
        return
    t = time.time()
    vecs = embed([c["text"] for c in chunks])
    np.save(INDEX / "vectors.npy", vecs)
    print(f"embeddings {vecs.shape} in {time.time() - t:.0f}s → {INDEX / 'vectors.npy'}")


if __name__ == "__main__":
    main()
