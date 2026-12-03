"""Схема БД на SQLAlchemy Core: таблицы описываются метаданными."""
from __future__ import annotations

from sqlalchemy import (
    Column, Index, Integer, MetaData, String, Table, Text, UniqueConstraint,
)

metadata = MetaData()

collections = Table(
    "collections", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("title", String(300), nullable=False),
    Column("query", String(200), nullable=False),
    Column("salary_from", Integer),
    Column("exclude_no_salary", Integer, default=0),
    Column("region", Text),
    Column("sources", Text, nullable=False),
    Column("status", String(20), nullable=False, default="new"),
    Column("progress", Text, default=""),
    Column("error", Text),
    Column("created_at", String(40), nullable=False),
    Column("finished_at", String(40)),
)

settings = Table(
    "settings", metadata,
    Column("key", String(100), primary_key=True),
    Column("value", Text),
)

vacancies = Table(
    "vacancies", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("collection_id", Integer, nullable=False),
    Column("source", String(60), nullable=False),
    Column("url", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("company", Text),
    Column("salary_min", Integer),
    Column("salary_max", Integer),
    Column("currency", String(8)),
    Column("period", String(10)),
    Column("email", String(200)),
    Column("description", Text),
    Column("skills", Text),
    Column("region", Text),
    Column("published_at", String(40)),
    Column("details_at", String(40)),
    Column("title_at", String(40)),
    Column("details_error", String(200)),
    Column("details_attempts", Integer, default=0),
    UniqueConstraint("collection_id", "url", name="uq_vacancy_collection_url"),
    Index("idx_vac_collection", "collection_id"),
)
