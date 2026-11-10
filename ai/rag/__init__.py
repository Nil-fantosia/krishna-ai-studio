"""RAG (Retrieval-Augmented Generation) built from scratch.

ingest.py  — download public-domain texts, clean, split by book/chapter, chunk, embed → data/rag/
store.py   — load the index; vector search (cosine), keyword search (BM25), hybrid fusion (RRF)
Learning notes: docs/learn/PHASE2_RAG.md
"""
