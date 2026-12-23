"""ChromaDB store for retrieved text. Embeddings are hashed words, so no model download or key is needed."""
import math
import uuid
from hashlib import blake2b

import chromadb

from .search import words

DIM = 1024


def embed(text: str) -> list[float]:
    v = [0.0] * DIM
    toks = words(text)
    for t in toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]:
        h = int.from_bytes(blake2b(t.encode(), digest_size=8).digest(), "big")
        v[h % DIM] += 1.0 if h >> 63 else -1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v] if toks else [1.0] + [0.0] * (DIM - 1)


def chunk(text: str, size: int = 1800, overlap: int = 250) -> list[str]:
    text = " ".join(text.split())
    out, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = text.rfind(". ", start + size // 2, end)
            end = cut + 1 if cut > 0 else end
        out.append(text[start:end])
        if end >= len(text):
            break
        start = end - overlap
    return out


class EvidenceStore:
    """One collection per research run, so evidence from one question never leaks into another."""

    def __init__(self, path: str = ""):
        self.client = chromadb.PersistentClient(path) if path else chromadb.EphemeralClient()
        self.name = "run-" + uuid.uuid4().hex
        self.col = self.client.create_collection(self.name, metadata={"hnsw:space": "cosine"}, embedding_function=None)
        self.seen: set[str] = set()

    def add(self, docs: list[dict]) -> None:
        for d in docs:
            if d["id"] in self.seen:
                continue
            self.seen.add(d["id"])
            parts = chunk(d["text"])
            self.col.add(ids=[f"{d['id']}#{i}" for i in range(len(parts))], documents=parts,
                         embeddings=[embed(d["title"] + " " + p) for p in parts],
                         metadatas=[{"source_id": d["id"], "authority": d["authority"]} for _ in parts])

    def query(self, text: str, k: int) -> list[dict]:
        n = self.col.count()
        if not n:
            return []
        r = self.col.query(query_embeddings=[embed(text)], n_results=min(k * 2, n))
        rows = [{"chunk_id": i, "text": t, "source_id": m["source_id"], "authority": m["authority"],
                 # A small preference for official text; it cannot outrank a much better match.
                 "score": 1 - dist + (0.05 if m["authority"] == "official" else 0)}
                for i, t, m, dist in zip(r["ids"][0], r["documents"][0], r["metadatas"][0], r["distances"][0])]
        return sorted(rows, key=lambda x: -x["score"])[:k]

    def close(self) -> None:
        self.client.delete_collection(self.name)
