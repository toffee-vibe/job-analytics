"""SQLite-репозитории: единственное место, где живёт SQL."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime
from typing import Iterable

from ....domain.vacancies.collection import Collection, CollectionStatus, Region
from ....domain.vacancies.vacancy import Company, Skills, Vacancy
from ....domain.shared.money import Currency, Money, Period
from .schema import migrate


class SqliteDatabase:
    def __init__(self, path: str) -> None:
        self.path = path
        self._lock = threading.RLock()
        self._connection: sqlite3.Connection | None = None

    @property
    def lock(self) -> threading.RLock:
        return self._lock

    def connection(self) -> sqlite3.Connection:
        with self._lock:
            if self._connection is None:
                os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
                self._connection = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
                self._connection.row_factory = sqlite3.Row
                self._connection.execute("PRAGMA journal_mode=WAL")
                migrate(self._connection)
            return self._connection


def _compact(path: str) -> None:
    """Возвращает место файлу базы, не блокируя запросы."""
    try:
        connection = sqlite3.connect(path, timeout=30)
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        connection.execute("VACUUM")
        connection.close()
    except sqlite3.Error:
        pass


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


class SqliteCollectionRepository:
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    def add(self, collection: Collection) -> Collection:
        with self._db.lock:
            connection = self._db.connection()
            cursor = connection.execute(
                "INSERT INTO collections (title, query, salary_from, exclude_no_salary,"
                " region, sources, status, progress, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    collection.title,
                    collection.query,
                    collection.salary_from,
                    int(collection.exclude_no_salary),
                    json.dumps(
                        [{"country": r.country, "name": r.name, "area": r.area}
                         for r in collection.regions],
                        ensure_ascii=False,
                    ),
                    json.dumps(list(collection.sources)),
                    collection.status.value,
                    collection.progress,
                    _iso(collection.created_at),
                ),
            )
            connection.commit()
            collection.id = cursor.lastrowid
            return collection

    def save(self, collection: Collection) -> None:
        with self._db.lock:
            connection = self._db.connection()
            connection.execute(
                "UPDATE collections SET status=?, progress=?, error=?, finished_at=? WHERE id=?",
                (collection.status.value, collection.progress, collection.error,
                 _iso(collection.finished_at), collection.id),
            )
            connection.commit()

    def _row_to_collection(self, row: sqlite3.Row) -> Collection:
        regions = json.loads(row["region"] or "[]")
        return Collection(
            id=row["id"],
            query=row["query"],
            sources=tuple(json.loads(row["sources"])),
            regions=tuple(Region(r.get("country", "RU"), r.get("name", ""), r.get("area"))
                          for r in regions),
            salary_from=row["salary_from"],
            exclude_no_salary=bool(row["exclude_no_salary"]),
            status=CollectionStatus(row["status"]),
            progress=row["progress"] or "",
            error=row["error"],
            created_at=_dt(row["created_at"]) or datetime.now(),
            finished_at=_dt(row["finished_at"]),
        )

    def get(self, collection_id: int) -> Collection | None:
        with self._db.lock:
            row = self._db.connection().execute(
                "SELECT * FROM collections WHERE id=?", (collection_id,)).fetchone()
        return self._row_to_collection(row) if row else None

    def all(self) -> list[Collection]:
        with self._db.lock:
            rows = self._db.connection().execute(
                "SELECT * FROM collections ORDER BY id DESC").fetchall()
        return [self._row_to_collection(r) for r in rows]

    def delete(self, collection_id: int) -> bool:
        with self._db.lock:
            connection = self._db.connection()
            removed = connection.execute(
                "DELETE FROM collections WHERE id=?", (collection_id,)).rowcount
            connection.execute("DELETE FROM vacancies WHERE collection_id=?", (collection_id,))
            connection.commit()
        if removed:
            # файл переписывается целиком и долго — только после коммита и вне лока
            threading.Thread(target=_compact, args=(self._db.path,), daemon=True).start()
        return bool(removed)

    def count_vacancies(self, collection_id: int) -> int:
        with self._db.lock:
            return self._db.connection().execute(
                "SELECT COUNT(*) FROM vacancies WHERE collection_id=?", (collection_id,)).fetchone()[0]


class SqliteVacancyRepository:
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    def save_many(self, collection_id: int, vacancies: Iterable[Vacancy]) -> int:
        rows = [
            (
                collection_id, v.source, v.url, v.title, v.company.name,
                v.salary.min, v.salary.max, v.salary.currency.value, v.salary.period.value,
                v.email, v.description, json.dumps(v.skills.as_list(), ensure_ascii=False),
                v.region, _iso(v.published_at),
            )
            for v in vacancies
        ]
        if not rows:
            return 0
        with self._db.lock:
            connection = self._db.connection()
            before = connection.total_changes
            connection.executemany(
                "INSERT OR IGNORE INTO vacancies (collection_id, source, url, title, company,"
                " salary_min, salary_max, currency, period, email, description, skills, region,"
                " published_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                rows,
            )
            connection.commit()
            return connection.total_changes - before

    def by_collection(self, collection_id: int) -> list[Vacancy]:
        with self._db.lock:
            rows = self._db.connection().execute(
                "SELECT * FROM vacancies WHERE collection_id=? ORDER BY id DESC",
                (collection_id,)).fetchall()
        result: list[Vacancy] = []
        for row in rows:
            result.append(Vacancy(
                source=row["source"], url=row["url"], title=row["title"],
                company=Company(row["company"] or ""),
                salary=Money(row["salary_min"], row["salary_max"],
                             Currency.parse(row["currency"]),
                             Period.parse(row["period"] if "period" in row.keys() else None)),
                region=row["region"], email=row["email"],
                description=row["description"] or "",
                skills=Skills.parse(json.loads(row["skills"] or "[]")),
                published_at=_dt(row["published_at"]),
            ))
        return result
