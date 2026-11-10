# Phase 2 — RAG (Retrieval-Augmented Generation) from scratch

Goal: stop the LLM from inventing scripture. Give it the *real text* at the moment it writes, make it
quote that text, and check the quote in code. Built 2026-11-10.

## What was built
| File | What it is |
|---|---|
| `config/corpus.json` | Which public-domain texts to use + regexes that find book/chapter headings |
| `ai/rag/ingest.py` | Download → clean → split by book/chapter → 280-word chunks (40 overlap) → embed |
| `ai/rag/store.py` | Search: vector (cosine), BM25 keyword, hybrid fusion (RRF) — no vector-DB library |
| `ai/director.py` | Grounded Director: retrieve → mine (with quote) → grounding check → critic → write (English) → translate (Hindi) → check |
| `config/channels.json` | Channel = niche + language + region + post times (`hi_mythology` active, `en_mythology` planned) |
| `data/` (git-ignored) | `corpus/raw/*.txt` (18.6 MB) and `rag/chunks.jsonl` + `rag/vectors.npy` (13,674 × 1024) |

```bash
python -m ai.rag.ingest --download            # once: texts + index (~22 min embedding on RTX 2070 S)
python -m ai.rag.store "Shiva holds Ganga on his head"
python -m ai.director --topic "..."           # or no topic: random seed themes from niches.json
```

Corpus (Project Gutenberg, public domain): Valmiki Ramayana (Griffith, #24869), Mahabharata
(Ganguli, #15474-15477), Vishnu Purana (M. N. Dutt, #66208 — Part V = life of Krishna).
1,878 + 493 + 125 chapters → 13,674 chunks, 3.5 M words.

## Concepts
1. **Why RAG.** An LLM's memory is fuzzy and confidently wrong (Phase 1: "Krishna = 10th avatar",
   "Bhagiratha burned his body"). RAG = *search first, then generate with the found text in the prompt*.
2. **Chunking with metadata.** Text is split at chapter headings first, then into overlapping windows.
   Every chunk keeps `cite` ("Mahabharata, Vana Parva, Section 109") → free, exact citations.
   Overlap (40 words) means a story crossing a chunk border is still found.
3. **Embeddings.** bge-m3 maps text to 1024 numbers; similar meaning → nearby vectors. Normalised to
   length 1, so cosine similarity is just a dot product: `vectors @ query` searches 13k chunks in ms.
   A vector DB (Chroma, Qdrant, pgvector) is this same idea plus storage/indexing for millions of rows.
4. **BM25.** The classic search-engine formula: rare words (names like *Bhagiratha*) count more;
   repeating a word helps less and less; long chunks are normalised. Good at exact names, bad at meaning.
5. **Hybrid + RRF.** Run both, fuse by rank: `score = Σ 1/(60 + rank)`. No need to compare a cosine
   (0–1) with a BM25 score (0–20+).
6. **Name normalisation.** Old translations write *Rámáyan, Gangá, Parāçara*. Unicode NFKD + dropping
   accents makes `ganga` match `Gangá`.
7. **Grounding check (code, not LLM).** The miner must copy an exact quote; `grounded()` checks the
   words really occur in the passage, in order (tolerating small slips). Invented quotes → idea dropped.
8. **Critic with evidence.** The critic now sees the passage next to each summary, so "faithfulness"
   means "matches this text", not "sounds right to me".
9. **Think in English, speak in Hindi.** Mining and writing happen in English (the model and the texts
   are strongest there); a separate, low-temperature translation step produces Hindi. Visual prompts are
   never sent to the translator, so they stay English.

## Results — same topic as Phase 1 (Bhagiratha brings Ganga down)
| | Phase 1 (no RAG) | Phase 2 (RAG) |
|---|---|---|
| Source | claimed Ramayana; story invented | Mahabharata, Vana Parva 109 (real passage) |
| Hallucination filter | — | 3 of 6 mined ideas dropped (quote not in passage) |
| Critic faithfulness | ≤ 6 → refused | **9 / 10** |
| Events | wrong ("burned his body", no Shiva) | correct (descent, gods watch, three streams, sea, libations) |
| Hindi | spelling errors | still weak: one garbled line, grammar slips |
| Time | ~60 s | 70 s, 6 LLM calls |

Search check: query "Shiva catches the Ganga in his matted hair…" → hybrid top-1 = Vana Parva 109
(the Bhagiratha–Shiva–Ganga passage). Vector search found it; BM25 alone preferred other "Ganga" cantos.

## Known weaknesses → next steps
- **Hindi quality** is now the weakest link (translation by an 8B model). Next: an *eval harness* —
  same 5 English scripts translated by qwen3:8b vs bigger/better-Hindi models (e.g. qwen3:14b,
  gemma3:12b) vs AI4Bharat IndicTrans2; score with a rubric. Pick the winner by data.
- **Key moment missing:** Shiva holding Ganga was in the passage but not in the script. Fix: the miner
  lists "must-show moments" and the checker verifies each appears in a shot.
- Two overlapping chunks of the same section can both be retrieved → deduplicate by chapter.
- No Bhagavata Purana (no public-domain English text found on Gutenberg); Vishnu Purana Part V covers
  Krishna's life for now.
