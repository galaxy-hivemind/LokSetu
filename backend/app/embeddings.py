"""Text embeddings for Case Memory (RAG).

- `GeminiEmbedder`: multilingual production embeddings (Marathi/Hindi query -> English precedent).
- `HashEmbedder`: offline, deterministic bag-of-n-grams vectors for tests and dev without a key.
  It only captures surface overlap, so use Gemini for real retrieval quality.
"""

import hashlib
import logging
import math
import re
import threading
import time
from collections import deque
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


class _RateLimiter:
    """Sliding-window limiter shared by every GeminiEmbedder: at most `limit` texts per minute.

    The Gemini free tier allows 100 embedding texts per minute, and every text in a batch counts.
    """

    def __init__(self, limit: int, window: float = 60.0):
        self.limit, self.window = limit, window
        self._events: deque[tuple[float, int]] = deque()
        self._lock = threading.Lock()

    def acquire(self, n: int) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                while self._events and now - self._events[0][0] >= self.window:
                    self._events.popleft()
                if sum(c for _, c in self._events) + n <= self.limit:
                    self._events.append((now, n))
                    return
                wait = self.window - (now - self._events[0][0]) + 0.1
            time.sleep(max(wait, 0.1))


_LIMITER = _RateLimiter(limit=90)


class GeminiEmbedder:
    BATCH = 45  # small batches so progress is committed often and a restart resumes quickly

    def __init__(self, api_key: str, model: str, dim: int):
        from google import genai
        from google.genai import types

        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=60_000))
        self.model = model
        self.dim = dim
        self.name = f"{model}-{dim}"

    def _call(self, batch: list[str], task_type: str):
        from google.genai import errors, types

        for attempt in range(6):
            _LIMITER.acquire(len(batch))
            try:
                return self._client.models.embed_content(
                    model=self.model,
                    contents=batch,
                    config=types.EmbedContentConfig(
                        task_type=task_type, output_dimensionality=self.dim
                    ),
                )
            except errors.ClientError as exc:
                if getattr(exc, "code", None) != 429 or attempt == 5:
                    raise
                m = re.search(r"retry in ([\d.]+)s", str(exc))
                delay = float(m.group(1)) + 1 if m else 30.0
                log.warning("Gemini embedding quota hit; waiting %.0fs", delay)
                time.sleep(delay)
        raise RuntimeError("unreachable")

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.BATCH):
            res = self._call(texts[i : i + self.BATCH], task_type)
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


def embed_history(db: Session, embedder: Embedder | None = None, batch: int = 45) -> int:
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
