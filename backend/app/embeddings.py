"""Text embeddings for Case Memory (RAG).

- `GeminiEmbedder`: multilingual production embeddings (Marathi/Hindi query -> English precedent).
- `HashEmbedder`: offline, deterministic bag-of-n-grams vectors for tests and dev without a key.
  It only captures surface overlap, so use Gemini for real retrieval quality.
"""

import hashlib
import logging
import math
import re
from functools import lru_cache
from typing import Protocol

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import HistoryCase

log = logging.getLogger(__name__)


class Embedder(Protocol):
    name: str
    dim: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def _normalise(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class HashEmbedder:
    def __init__(self, dim: int):
        self.dim = dim
        self.name = f"hash-{dim}"

    def _features(self, text: str) -> list[str]:
        words = re.findall(r"\w+", text.lower())
        feats = list(words)
        for w in words:
            padded = f"#{w}#"
            feats += [padded[i : i + 3] for i in range(len(padded) - 2)]
        return feats

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for feat in self._features(text):
            h = int.from_bytes(hashlib.md5(feat.encode()).digest()[:8], "little")
            vec[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        return _normalise(vec)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class GeminiEmbedder:
    BATCH = 100

    def __init__(self, api_key: str, model: str, dim: int):
        from google import genai

        self._client = genai.Client(api_key=api_key)
        self.model = model
        self.dim = dim
        self.name = f"{model}-{dim}"

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        from google.genai import types

        out: list[list[float]] = []
        for i in range(0, len(texts), self.BATCH):
            res = self._client.models.embed_content(
                model=self.model,
                contents=texts[i : i + self.BATCH],
                config=types.EmbedContentConfig(
                    task_type=task_type, output_dimensionality=self.dim
                ),
            )
            # Truncated Gemini embeddings are not unit-length; normalise for cosine search.
            out += [_normalise(list(e.values)) for e in res.embeddings]
        return out

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, "RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]


@lru_cache
def get_embedder() -> Embedder:
    s = get_settings()
    provider = s.resolved_embedding_provider
    if provider == "gemini":
        if not s.gemini_api_key:
            raise RuntimeError("EMBEDDING_PROVIDER=gemini needs GEMINI_API_KEY")
        return GeminiEmbedder(s.gemini_api_key, s.embedding_model, s.embedding_dim)
    if provider == "hash":
        return HashEmbedder(s.embedding_dim)
    raise ValueError(f"Unknown EMBEDDING_PROVIDER: {provider}")


def history_document(case: HistoryCase) -> str:
    """The text embedded for a past case: complaint, category and how it was resolved."""
    parts = [case.complaint_text, f"Category: {case.category} / {case.subcategory}"]
    if case.resolution_text:
        parts.append(f"Resolution: {case.resolution_text}")
    return "\n".join(parts)


def embed_history(db: Session, embedder: Embedder | None = None, batch: int = 200) -> int:
    """Embed history cases that are missing an embedding or were embedded by another model."""
    embedder = embedder or get_embedder()
    pending = db.scalars(
        select(HistoryCase).where(
            or_(
                HistoryCase.embedding.is_(None),
                HistoryCase.embedding_model.is_(None),
                HistoryCase.embedding_model != embedder.name,
            )
        )
    ).all()
    for i in range(0, len(pending), batch):
        chunk = pending[i : i + batch]
        vectors = embedder.embed_documents([history_document(c) for c in chunk])
        for case, vec in zip(chunk, vectors, strict=True):
            case.embedding = vec
            case.embedding_model = embedder.name
        db.commit()
        log.info("Embedded %d/%d history cases", i + len(chunk), len(pending))
    return len(pending)
