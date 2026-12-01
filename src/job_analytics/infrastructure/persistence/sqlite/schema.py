"""Схема SQLite и миграции. Отдельно от репозиториев, чтобы версионировать."""
from __future__ import annotations

import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS collections (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  query TEXT NOT NULL,
  salary_from INTEGER,
  exclude_no_salary INTEGER DEFAULT 0,
  region TEXT,
  sources TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'new',
  progress TEXT DEFAULT '',
  error TEXT,
  created_at TEXT NOT NULL,
  finished_at TEXT
);
CREATE TABLE IF NOT EXISTS vacancies (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  collection_id INTEGER NOT NULL,
  source TEXT NOT NULL,
  url TEXT NOT NULL,
  title TEXT NOT NULL,
  company TEXT,
  salary_min INTEGER,
  salary_max INTEGER,
  currency TEXT,
  period TEXT,
  email TEXT,
  description TEXT,
  skills TEXT,
  region TEXT,
  published_at TEXT,
  UNIQUE (collection_id, url)
);
CREATE INDEX IF NOT EXISTS idx_vac_collection ON vacancies (collection_id);
"""

MIGRATIONS: tuple[tuple[str, str], ...] = (
    ("collections.region", "ALTER TABLE collections ADD COLUMN region TEXT"),
    ("vacancies.period", "ALTER TABLE vacancies ADD COLUMN period TEXT"),
)


def migrate(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA)
    for _, statement in MIGRATIONS:
        try:
            connection.execute(statement)
        except sqlite3.OperationalError:
            pass
    connection.commit()
