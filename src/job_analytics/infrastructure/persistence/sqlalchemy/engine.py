"""Движок SQLAlchemy и подготовка схемы."""
from __future__ import annotations

import os
from contextlib import contextmanager

try:  # на Windows flock недоступен: схему инициализируем без блокировки
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None  # type: ignore[assignment]

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.pool import QueuePool

from .models import metadata

# Колонки, появившиеся после первых версий: старые базы надо довести до схемы.
# Без них сбор молча писал бы «готов» с нулём вакансий.
MIGRATIONS = (
    ("vacancies", "details_at", "ALTER TABLE vacancies ADD COLUMN details_at VARCHAR(40)"),
    ("vacancies", "title_at", "ALTER TABLE vacancies ADD COLUMN title_at VARCHAR(40)"),
    ("vacancies", "details_error", "ALTER TABLE vacancies ADD COLUMN details_error VARCHAR(200)"),
    ("vacancies", "details_attempts",
     "ALTER TABLE vacancies ADD COLUMN details_attempts INTEGER DEFAULT 0"),
    ("vacancies", "period", "ALTER TABLE vacancies ADD COLUMN period VARCHAR(10)"),
    ("collections", "region", "ALTER TABLE collections ADD COLUMN region TEXT"),
)

INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_vac_details ON vacancies(details_at, source)",
    "CREATE INDEX IF NOT EXISTS idx_vac_title_at ON vacancies(title_at)",
    "CREATE INDEX IF NOT EXISTS idx_vac_company ON vacancies(company)",
    "CREATE INDEX IF NOT EXISTS idx_vac_stream ON vacancies(collection_id, id DESC)",
)


@contextmanager
def _locked(path: str):
    """Один инициализатор схемы за раз: create_all не атомарен между процессами."""
    lock_path = path + ".lock"
    os.makedirs(os.path.dirname(lock_path) or ".", exist_ok=True)
    handle = open(lock_path, "w")
    try:
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_UN)
        handle.close()


def make_engine(path: str = "data/app.db") -> Engine:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    engine = create_engine(
        f"sqlite+pysqlite:///{path}",
        poolclass=QueuePool,
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_connection, _record):  # noqa: ANN001
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
        # встроенный lower() в SQLite сворачивает только латиницу: «АНАЛИТИК»
        # иначе не находится по «аналитик»
        dbapi_connection.create_function(
            "py_casefold", 1,
            lambda value: value.casefold() if isinstance(value, str) else value,
            deterministic=True,
        )

    with _locked(path):
        metadata.create_all(engine)
        _migrate(engine)
    return engine


def _columns(conn, table: str) -> set[str]:  # noqa: ANN001
    return {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")}


def _migrate(engine: Engine) -> None:
    """Доводим старую базу до текущей схемы. Идемпотентно и под блокировкой."""
    with engine.begin() as conn:
        cache: dict[str, set[str]] = {}
        for table, column, statement in MIGRATIONS:
            if table not in cache:
                cache[table] = _columns(conn, table)
            if column not in cache[table]:
                conn.exec_driver_sql(statement)
                cache[table].add(column)
        for statement in INDEXES:
            conn.exec_driver_sql(statement)
