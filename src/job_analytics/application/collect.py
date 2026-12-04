"""Сценарий сбора: каждая площадка — адаптер, домен решает, что сохранять."""
from __future__ import annotations

import json
import traceback
from datetime import datetime, timedelta, timezone

from ..domain.vacancies.collection import InvalidTransition
from ..domain.vacancies.vacancy import Vacancy
from .ports import CollectionRepository, JobSource, SearchCriteria, VacancyRepository

MAX_AGE_DAYS = 120


class CollectVacancies:
    def __init__(
        self,
        collections: CollectionRepository,
        vacancies: VacancyRepository,
        sources: dict[str, JobSource],
        settings: object | None = None,
        max_age_days: int = MAX_AGE_DAYS,
        cancellation: object | None = None,
    ) -> None:
        self._collections = collections
        self._vacancies = vacancies
        self._sources = sources
        self._settings = settings
        self._max_age = timedelta(days=max_age_days)
        self._cancellation = cancellation

    def _cancelled(self, collection_id: int) -> bool:
        return bool(self._cancellation and self._cancellation.is_cancelled(collection_id))

    def _abandon(self, collection_id: int) -> None:
        """Сбор удалили: убираем то, что успело записаться, и снимаем флаг."""
        try:
            self._collections.delete(collection_id)
        finally:
            if self._cancellation is not None:
                self._cancellation.clear(collection_id)

    def _telegram_settings(self) -> tuple[tuple[str, ...], dict | None]:
        if self._settings is None:
            return (), None
        channels = self._settings.get("telegram_channels") or ""
        template = self._settings.get("telegram_template") or ""
        parsed_channels = tuple(
            part.strip() for part in channels.split(",") if part.strip())
        try:
            parsed_template = json.loads(template) if template.strip() else None
        except ValueError:
            parsed_template = None
        return parsed_channels, parsed_template

    def __call__(self, collection_id: int) -> None:
        if self._cancelled(collection_id):
            self._abandon(collection_id)
            return
        collection = self._collections.get(collection_id)
        if collection is None:
            return
        try:
            collection.start()
        except InvalidTransition:
            return  # уже идёт или завершён
        self._collections.save(collection)

        errors: list[str] = []
        now = datetime.now(timezone.utc)
        try:
            for key in collection.sources:
                if self._cancelled(collection_id):
                    self._abandon(collection_id)
                    return  # сбор удалили — не пишем ничего
                source = self._sources.get(key)
                if source is None:
                    errors.append(f"{key}: площадка не найдена")
                    continue
                if (collection.countries and source.country != "GLOBAL"
                        and source.country not in collection.countries):
                    continue
                collection.report(f"{source.name}: поиск")
                self._collections.save(collection)

                channels, template = self._telegram_settings()
                criteria = SearchCriteria(
                    query=collection.query,
                    salary_from=collection.salary_from,
                    only_with_salary=collection.exclude_no_salary,
                    areas=tuple(collection.areas),
                    channels=channels,
                    template=template,
                    # текстовый фильтр по региону — только для выбранного города
                    region_name=(collection.regions[0].name
                                 if len(collection.regions) == 1 and collection.regions[0].area
                                 else None),
                )
                try:
                    raw = source.search(
                        criteria,
                        lambda found, note, _s=source: self._progress(collection, _s, note),
                    )
                except Exception as exc:  # одна площадка упала — остальные продолжаем
                    errors.append(f"{source.name}: {exc}")
                    continue

                fresh = [
                    vacancy
                    for vacancy in (Vacancy.from_raw(item) for item in raw)
                    if vacancy is not None and vacancy.is_fresh(now, self._max_age)
                ]
                if self._cancelled(collection_id):
                    self._abandon(collection_id)
                    return
                added = self._vacancies.save_many(collection_id, fresh)
                collection.report(f"{source.name}: +{added}, всего {self._collections.count_vacancies(collection_id)}")
                self._collections.save(collection)
        except Exception:
            try:
                collection.fail(traceback.format_exc(limit=3))
                self._collections.save(collection)
            except Exception:  # noqa: BLE001
                pass
            return

        if self._cancelled(collection_id):
            self._abandon(collection_id)
            return

        try:
            total = self._collections.count_vacancies(collection_id)
            if errors and total == 0:
                collection.fail("; ".join(errors))
            else:
                collection.finish("; ".join(errors) or None)
        except Exception:  # noqa: BLE001 — сбор не должен остаться в running
            collection.fail(traceback.format_exc(limit=3))
        finally:
            try:
                self._collections.save(collection)
            except Exception:  # noqa: BLE001
                pass

    def _progress(self, collection, source: JobSource, note: str) -> None:
        collection.report(f"{source.name}: {note}")
        self._collections.save(collection)
