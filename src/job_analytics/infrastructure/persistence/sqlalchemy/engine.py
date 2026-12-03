"""Движок SQLAlchemy и подготовка схемы."""
from __future__ import annotations

import os

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.pool import QueuePool

from .models import metadata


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

    metadata.create_all(engine)
    _migrate(engine)
    return engine


def _migrate(engine: Engine) -> None:
    """Доводим старую базу до текущей схемы: SQLite не умеет ADD COLUMN IF NOT EXISTS."""
    with engine.begin() as conn:
        columns = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(vacancies)")}
        if "details_at" not in columns:
            conn.exec_driver_sql("ALTER TABLE vacancies ADD COLUMN details_at VARCHAR(40)")
        if "title_at" not in columns:
            conn.exec_driver_sql("ALTER TABLE vacancies ADD COLUMN title_at VARCHAR(40)")
        if "details_error" not in columns:
            conn.exec_driver_sql("ALTER TABLE vacancies ADD COLUMN details_error VARCHAR(200)")
