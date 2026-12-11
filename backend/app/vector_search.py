"""Top-k similar-case retrieval over the mock grievance history.

Postgres uses pgvector's cosine distance operator; SQLite falls back to numpy in memory
(fine for the 800-row dev corpus).
"""

from dataclasses import dataclass

import numpy as np
from sqlalchemy import Float, select, text
from sqlalchemy.orm import Session, undefer

from app.db import is_postgres
from app.embeddings import Embedder, get_embedder
from app.models import HistoryCase
from app.observability import observation, trace_text


@dataclass
class Match:
    case: HistoryCase
    similarity: float


def search_similar(
    db: Session,
    query: str,
    k: int = 5,
    category_id: str | None = None,
    taluka: str | None = None,
    embedder: Embedder | None = None,
) -> list[Match]:
    embedder = embedder or get_embedder()
    with observation(
        "embed-query", as_type="embedding", model=embedder.name, input=trace_text(query)
    ) as emb:
        qvec = embedder.embed_query(query)
        emb.update(output={"dimensions": len(qvec)})

    stmt = select(HistoryCase).where(
        HistoryCase.embedding.is_not(None), HistoryCase.embedding_model == embedder.name
    )
    if category_id:
        stmt = stmt.where(HistoryCase.category_id == category_id)
    if taluka:
        stmt = stmt.where(HistoryCase.taluka == taluka)

    if is_postgres():
        # The right-hand side takes the column's own type, so it is bound as a pgvector value.
        distance = HistoryCase.embedding.op("<=>", return_type=Float)(qvec)
        rows = db.execute(
            stmt.add_columns(distance.label("distance")).order_by(text("distance")).limit(k)
        )
        return [Match(case=row[0], similarity=round(1.0 - float(row[1]), 4)) for row in rows]

    cases = db.scalars(stmt.options(undefer(HistoryCase.embedding))).all()
    if not cases:
        return []
    matrix = np.asarray([c.embedding for c in cases], dtype=np.float32)
    sims = matrix @ np.asarray(qvec, dtype=np.float32)
    top = np.argsort(-sims)[:k]
    return [Match(case=cases[i], similarity=round(float(sims[i]), 4)) for i in top]
