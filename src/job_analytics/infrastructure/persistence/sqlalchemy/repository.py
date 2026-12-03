"""Репозитории на SQLAlchemy Core: SQL живёт только здесь."""
from __future__ import annotations

import json
import time
from datetime import datetime
from typing import Iterable

from sqlalchemy import Engine, and_, delete, func, insert, or_, select, update
import structlog
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from ....domain.shared.money import Currency, Money, Period
from ....domain.vacancies.collection import Collection, CollectionStatus, Region
from ....domain.vacancies.vacancy import Company, Skills, Vacancy
from .models import collections, settings, vacancies

log = structlog.get_logger("job_analytics.repository")


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


class SqlAlchemyCollectionRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, collection: Collection) -> Collection:
        with self._engine.begin() as conn:
            result = conn.execute(insert(collections).values(
                title=collection.title,
                query=collection.query,
                salary_from=collection.salary_from,
                exclude_no_salary=int(collection.exclude_no_salary),
                region=json.dumps(
                    [{"country": r.country, "name": r.name, "area": r.area}
                     for r in collection.regions], ensure_ascii=False),
                sources=json.dumps(list(collection.sources)),
                status=collection.status.value,
                progress=collection.progress,
                created_at=_iso(collection.created_at),
            ))
            collection.id = result.inserted_primary_key[0]
            return collection

    def save(self, collection: Collection) -> None:
        with self._engine.begin() as conn:
            conn.execute(update(collections)
                         .where(collections.c.id == collection.id)
                         .values(status=collection.status.value,
                                 progress=collection.progress,
                                 error=collection.error,
                                 finished_at=_iso(collection.finished_at)))

    @staticmethod
    def _row_to_collection(row) -> Collection:  # noqa: ANN001
        try:
            regions = json.loads(row.region or "[]")
        except (ValueError, TypeError):
            regions = []
        return Collection(
            id=row.id,
            query=row.query,
            sources=tuple(json.loads(row.sources)),
            regions=tuple(Region(r.get("country", "RU"), r.get("name", ""), r.get("area"))
                          for r in regions),
            salary_from=row.salary_from,
            exclude_no_salary=bool(row.exclude_no_salary),
            status=CollectionStatus(row.status),
            progress=row.progress or "",
            error=row.error,
            created_at=_dt(row.created_at) or datetime.now(),
            finished_at=_dt(row.finished_at),
        )

    def get(self, collection_id: int) -> Collection | None:
        with self._engine.connect() as conn:
            row = conn.execute(select(collections).where(collections.c.id == collection_id)).first()
        return self._row_to_collection(row) if row else None

    def all(self) -> list[Collection]:
        with self._engine.connect() as conn:
            rows = conn.execute(select(collections).order_by(collections.c.id.desc())).all()
        result = []
        for row in rows:
            try:
                result.append(self._row_to_collection(row))
            except Exception:  # noqa: BLE001 — битая запись не должна ломать список
                continue
        return result

    def delete(self, collection_id: int) -> bool:
        """Удаляет сбор и его вакансии. Идущий сбор удалять нельзя."""
        with self._engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            result = conn.execute(
                delete(collections)
                .where(collections.c.id == collection_id)
                .where(collections.c.status != CollectionStatus.RUNNING.value))
            if not result.rowcount:
                return False
            conn.execute(delete(vacancies).where(vacancies.c.collection_id == collection_id))
            return True

    def has_running(self) -> bool:
        with self._engine.connect() as conn:
            row = conn.execute(
                select(func.count()).select_from(collections)
                .where(collections.c.status == CollectionStatus.RUNNING.value)).scalar_one()
        return bool(row)

    def fail_stale(self, reason: str) -> int:
        """Сбор, прерванный перезапуском, не должен висеть в статусе running."""
        with self._engine.begin() as conn:
            result = conn.execute(
                update(collections)
                .where(collections.c.status == CollectionStatus.RUNNING.value)
                .values(status=CollectionStatus.FAILED.value, error=reason,
                        finished_at=datetime.now().isoformat(timespec="seconds")))
            return int(result.rowcount or 0)

    def count_vacancies(self, collection_id: int) -> int:
        with self._engine.connect() as conn:
            return conn.execute(
                select(func.count()).select_from(vacancies)
                .where(vacancies.c.collection_id == collection_id)).scalar_one()

    def counts(self) -> dict[int, int]:
        """Счётчики по всем сборам одним запросом вместо N+1."""
        with self._engine.connect() as conn:
            rows = conn.execute(
                select(vacancies.c.collection_id, func.count())
                .group_by(vacancies.c.collection_id)).all()
        return {row[0]: row[1] for row in rows}


class SqlAlchemySettingsRepository:
    """Пользовательские настройки: каналы Telegram и шаблон разбора."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get(self, key: str) -> str | None:
        with self._engine.connect() as conn:
            row = conn.execute(select(settings.c.value).where(settings.c.key == key)).first()
        return row.value if row else None

    def set(self, key: str, value: str) -> None:
        statement = sqlite_insert(settings).values(key=key, value=value)
        statement = statement.on_conflict_do_update(
            index_elements=["key"], set_={"value": value})
        with self._engine.begin() as conn:
            conn.execute(statement)


class SqlAlchemyVacancyRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._facets_cache: tuple[float, dict] | None = None

    def save_many(self, collection_id: int, vacancies_iter: Iterable[Vacancy]) -> int:
        rows = [
            dict(collection_id=collection_id, source=v.source, url=v.url, title=v.title,
                 company=v.company.name, salary_min=v.salary.min, salary_max=v.salary.max,
                 currency=v.salary.currency.value, period=v.salary.period.value,
                 email=v.email, description=v.description,
                 skills=json.dumps(v.skills.as_list(), ensure_ascii=False),
                 region=v.region, published_at=_iso(v.published_at))
            for v in vacancies_iter
        ]
        if not rows:
            return 0
        saved = 0
        # SQLite не любит тысячи параметров в одном запросе — пишем пачками.
        # Каждая пачка в своей транзакции: одна плохая строка не отменяет всё.
        chunk = 400
        for start in range(0, len(rows), chunk):
            try:
                with self._engine.begin() as conn:
                    statement = sqlite_insert(vacancies).values(
                        rows[start:start + chunk]).on_conflict_do_nothing(
                        index_elements=["collection_id", "url"])
                    result = conn.execute(statement)
                    saved += int(result.rowcount or 0)
            except Exception as exc:  # noqa: BLE001
                log.warning("batch_insert_failed", offset=start, size=len(rows[start:start + chunk]),
                            error=str(exc)[:120])
                # повторяем по одной строке: теряется только битая, а не весь чанк
                for row in rows[start:start + chunk]:
                    try:
                        with self._engine.begin() as conn:
                            statement = sqlite_insert(vacancies).values(row) \
                                .on_conflict_do_nothing(index_elements=["collection_id", "url"])
                            saved += int(conn.execute(statement).rowcount or 0)
                    except Exception as row_exc:  # noqa: BLE001
                        log.warning("row_insert_failed", url=str(row.get("url"))[:80],
                                    error=str(row_exc)[:120])
        return saved

    def pending_details(self, limit: int = 200) -> list[tuple[int, str, str]]:
        """Вакансии без деталей. Порядок — от старых к новым и от менее
        «проблемных»: иначе одни и те же битые строки блокируют очередь."""
        with self._engine.connect() as conn:
            rows = conn.execute(
                select(vacancies.c.id, vacancies.c.url, vacancies.c.title)
                .where(vacancies.c.details_at.is_(None))
                .where(vacancies.c.source == "hh.ru")
                .where(func.coalesce(vacancies.c.details_attempts, 0) < 3)
                .order_by(func.coalesce(vacancies.c.details_attempts, 0),
                          vacancies.c.id.asc())
                .limit(limit)
            ).all()
        return [(row.id, row.url, row.title) for row in rows]

    def described_without_skills(self, limit: int = 200) -> list[tuple[int, str, str]]:
        """Уже с описанием, но без навыков: можно разобрать без запроса к сайту."""
        with self._engine.connect() as conn:
            rows = conn.execute(
                select(vacancies.c.id, vacancies.c.title, vacancies.c.description)
                .where(vacancies.c.details_at.is_(None))
                .where(vacancies.c.description.is_not(None))
                .where(vacancies.c.description != "")
                .limit(limit)
            ).all()
        return [(row.id, row.title, row.description) for row in rows]

    def titled_without_skills(self, limit: int = 500) -> list[tuple[int, str]]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                select(vacancies.c.id, vacancies.c.title)
                .where(vacancies.c.title_at.is_(None))
                .limit(limit)
            ).all()
        return [(row.id, row.title) for row in rows]

    def set_skills(self, vacancy_id: int, skills: list[str] | None) -> None:
        values = {"title_at": datetime.now().isoformat(timespec="seconds")}
        if skills:
            values["skills"] = json.dumps(skills, ensure_ascii=False)
        with self._engine.begin() as conn:
            conn.execute(update(vacancies).where(vacancies.c.id == vacancy_id).values(**values))

    def mark_attempt(self, vacancy_id: int, error: str) -> None:
        """Считаем попытки: после третьей строка покидает очередь, а не висит вечно."""
        with self._engine.begin() as conn:
            attempts = conn.execute(
                select(func.coalesce(vacancies.c.details_attempts, 0))
                .where(vacancies.c.id == vacancy_id)).scalar_one() + 1
            values = {"details_error": error[:200], "details_attempts": attempts}
            if attempts >= 3:
                values["details_at"] = datetime.now().isoformat(timespec="seconds")
            conn.execute(update(vacancies).where(vacancies.c.id == vacancy_id).values(**values))

    def save_details(self, vacancy_id: int, description: str, skills: list[str],
                     published_at: str | None, email: str | None) -> None:
        values = {
            "description": description[:4000],
            "skills": json.dumps(skills, ensure_ascii=False),
            "details_at": datetime.now().isoformat(timespec="seconds"),
            "details_error": None,
        }
        if published_at:
            values["published_at"] = published_at
        if email:
            values["email"] = email
        with self._engine.begin() as conn:
            conn.execute(update(vacancies).where(vacancies.c.id == vacancy_id).values(**values))

    def skills_coverage(self, collection_id: int) -> tuple[int, int]:
        with self._engine.connect() as conn:
            total = conn.execute(
                select(func.count()).select_from(vacancies)
                .where(vacancies.c.collection_id == collection_id)).scalar_one()
            filled = conn.execute(
                select(func.count()).select_from(vacancies)
                .where(vacancies.c.collection_id == collection_id)
                .where((vacancies.c.skills.is_not(None)) & (vacancies.c.skills != "[]"))
            ).scalar_one()
        return int(filled), int(total)

    @staticmethod
    def _skills(raw: str | None) -> Skills:
        """Битый JSON в колонке не должен ронять всю выдачу."""
        try:
            values = json.loads(raw or "[]")
        except (ValueError, TypeError):
            log.warning("broken_skills_json", raw=str(raw)[:80])
            return Skills()
        return Skills.parse(values if isinstance(values, list) else [])

    @classmethod
    def _to_vacancy(cls, row) -> Vacancy:  # noqa: ANN001
        return Vacancy(
            source=row.source, url=row.url, title=row.title,
            company=Company(row.company or ""),
            salary=Money(row.salary_min, row.salary_max,
                         Currency.parse(row.currency), Period.parse(row.period)),
            region=row.region, email=row.email, description=row.description or "",
            skills=cls._skills(row.skills),
            published_at=_dt(row.published_at),
        )

    def by_collection(self, collection_id: int) -> list[Vacancy]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                select(vacancies).where(vacancies.c.collection_id == collection_id)
                .order_by(vacancies.c.id.desc())).all()
        return [self._to_vacancy(row) for row in rows]

    @staticmethod
    def _like(column, term: str):  # noqa: ANN001
        """LIKE с экранированием % и _ и с учётом регистра кириллицы."""
        escaped = (term.replace("\\", "\\\\")
                   .replace("%", "\\%").replace("_", "\\_"))
        return func.py_casefold(column).like(f"%{escaped.casefold()}%", escape="\\")

    @staticmethod
    def _skill_like(column, skill: str):  # noqa: ANN001
        escaped = (skill.replace("\\", "\\\\")
                   .replace("%", "\\%").replace("_", "\\_"))
        return func.py_casefold(column).like(f'%"{escaped.casefold()}"%', escape="\\")

    def search(self, terms: tuple[str, ...], fields: tuple[str, ...],
               limit: int = 50000, offset: int = 0, skills: tuple[str, ...] = (),
               excluded_skills: tuple[str, ...] = (),
               companies: tuple[str, ...] = (),
               excluded_companies: tuple[str, ...] = ()) -> list[Vacancy]:
        """Поиск по всему собранному корпусу, без привязки к сбору.

        Навыки и компании фильтруются в SQL: иначе на каждый запрос в память
        поднимался весь корпус вместе с описаниями.
        """
        if not terms:
            return []  # пустой запрос — не повод читать весь корпус
        conditions = []
        # навык ищем вместе с кавычками JSON: «"Java"» не совпадёт с «"JavaScript"»
        for skill in skills:
            conditions.append(self._skill_like(vacancies.c.skills, skill))
        for skill in excluded_skills:
            conditions.append(~self._skill_like(vacancies.c.skills, skill))
        for company in companies:
            conditions.append(self._like(vacancies.c.company, company))
        for company in excluded_companies:
            conditions.append(~self._like(vacancies.c.company, company))
        for term in terms:
            parts = []
            if "title" in fields:
                parts.append(self._like(vacancies.c.title, term))
            if "description" in fields:
                parts.append(self._like(vacancies.c.description, term))
            if "skills" in fields:
                parts.append(self._like(vacancies.c.skills, term))
            if not parts:
                parts.append(self._like(vacancies.c.title, term))
            conditions.append(or_(*parts))
        statement = select(vacancies).where(and_(*conditions)).order_by(vacancies.c.id.desc())
        with self._engine.connect() as conn:
            rows = conn.execute(statement.limit(limit).offset(offset)).all()
        return [self._to_vacancy(row) for row in rows]

    def facets(self, limit: int = 300) -> dict:
        """Значения для подсказок в фильтрах: считаем в SQL, кешируем на минуту."""
        cached = self._facets_cache
        if cached and time.monotonic() - cached[0] < 60:
            return cached[1]
        with self._engine.connect() as conn:
            companies = conn.execute(
                select(vacancies.c.company, func.count().label("n"))
                .where(vacancies.c.company.is_not(None))
                .where(vacancies.c.company != "")
                .group_by(vacancies.c.company).order_by(func.count().desc()).limit(limit)
            ).all()
            # json_each разбирает навыки в SQL: никаких произвольных срезов
            skills = conn.exec_driver_sql(
                "SELECT value AS skill, COUNT(*) AS n "
                "FROM vacancies, json_each(vacancies.skills) "
                "WHERE vacancies.skills IS NOT NULL AND json_valid(vacancies.skills) "
                "GROUP BY value ORDER BY n DESC LIMIT ?", (limit,)
            ).all()
        data = {"companies": [row.company for row in companies],
                "skills": [row.skill for row in skills]}
        self._facets_cache = (time.monotonic(), data)
        return data
