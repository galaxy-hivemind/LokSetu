"""Database engine, session factory and the dialect-aware embedding column."""

from collections.abc import Iterator

from sqlalchemy import JSON, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

from app.config import get_settings


class Base(DeclarativeBase):
    pass


class Embedding(TypeDecorator):
    """pgvector `vector(dim)` on Postgres, a JSON float list everywhere else."""

    impl = JSON(none_as_null=True)
    cache_ok = True

    def __init__(self, dim: int):
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            from pgvector.sqlalchemy import Vector

            return dialect.type_descriptor(Vector(self.dim))
        return dialect.type_descriptor(JSON(none_as_null=True))

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return [float(v) for v in value]

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return [float(v) for v in value]


def _make_engine(url: str):
    if url.startswith("sqlite"):
        return create_engine(url, pool_pre_ping=True, connect_args={"check_same_thread": False})
    # Small pool (serverless runs many short-lived instances) and no server-side prepared
    # statements, which a pooled connection (pgbouncer, Neon's pooler) cannot keep.
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=2,
        pool_recycle=300,
        connect_args={"prepare_threshold": None},
    )


engine = _make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def is_postgres() -> bool:
    return engine.dialect.name == "postgresql"


def init_db() -> None:
    from app import models  # noqa: F401  (register tables)

    # Every serverless cold start runs this. One query settles the usual case (schema already there)
    # instead of dozens of round trips to the database.
    if is_postgres() and _schema_is_current():
        return
    if is_postgres():
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)
    _add_missing_columns()


def _schema_is_current() -> bool:
    with engine.connect() as conn:
        have = set(
            conn.execute(
                text(
                    "SELECT table_name, column_name FROM information_schema.columns "
                    "WHERE table_schema = current_schema()"
                )
            ).tuples()
        )
    return all(
        (table.name, col.name) in have
        for table in Base.metadata.sorted_tables
        for col in table.columns
    )


def _add_missing_columns() -> None:
    """Lightweight forward migration: add new nullable columns to tables that already exist.

    Keeps a developer database (and its slowly built embeddings) usable after a schema change.
    Alembic is the proper tool once the schema settles.
    """
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not inspector.has_table(table.name):
                continue
            have = {c["name"] for c in inspector.get_columns(table.name)}
            for col in table.columns:
                if col.name in have or not col.nullable:
                    continue
                ddl = col.type.compile(dialect=engine.dialect)
                conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {col.name} {ddl}"))


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
