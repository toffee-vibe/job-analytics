"""Запросы: только чтение, без побочных эффектов."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain.vacancies.analysis import Analysis
from ..domain.vacancies.filters import AnalysisFilters
from dataclasses import replace

from .dto import AnalysisView, CollectionView, VacancyView
from .ports import CollectionRepository, VacancyRepository


@dataclass(frozen=True, slots=True)
class ListCollections:
    pass


@dataclass(slots=True)
class ListCollectionsHandler:
    collections: CollectionRepository

    def __call__(self, _: ListCollections) -> list[CollectionView]:
        return [
            CollectionView.of(c, self.collections.count_vacancies(c.id or 0))
            for c in self.collections.all()
        ]


@dataclass(frozen=True, slots=True)
class TelegramSettingsQuery:
    pass


@dataclass(slots=True)
class TelegramSettingsHandler:
    settings: object  # SettingsRepository

    def __call__(self, _: TelegramSettingsQuery) -> dict:
        channels = self.settings.get("telegram_channels") or ""
        template = self.settings.get("telegram_template") or ""
        return {
            "channels": [c.strip() for c in channels.split(",") if c.strip()],
            "template": template,
        }


@dataclass(frozen=True, slots=True)
class CollectionAnalysisQuery:
    collection_id: int
    filters: AnalysisFilters = AnalysisFilters()


@dataclass(slots=True)
class CollectionAnalysisHandler:
    collections: CollectionRepository
    vacancies: VacancyRepository

    def __call__(self, query: CollectionAnalysisQuery) -> AnalysisView | None:
        collection = self.collections.get(query.collection_id)
        if collection is None:
            return None
        rows = [v for v in self.vacancies.by_collection(query.collection_id)
                if query.filters.matches(v)]
        view = CollectionView.of(collection, self.collections.count_vacancies(query.collection_id))
        result = AnalysisView.of(Analysis.build(rows), view)
        # самопроверка: какая доля вакансий с текстом реально содержит запрос
        words = [w.lower() for w in collection.query.split() if len(w) > 2]
        described = [v for v in rows if v.description]
        if words and described:
            hits = sum(1 for v in described
                       if any(w in (v.title + " " + v.description).lower() for w in words))
            result = replace(result, relevance=round(hits / len(described), 3))
        return result


@dataclass(frozen=True, slots=True)
class CollectionLinksQuery:
    collection_id: int
    filters: AnalysisFilters = AnalysisFilters()


@dataclass(slots=True)
class CollectionLinksHandler:
    collections: CollectionRepository
    vacancies: VacancyRepository

    def __call__(self, query: CollectionLinksQuery) -> list[VacancyView] | None:
        if self.collections.get(query.collection_id) is None:
            return None
        rows = [v for v in self.vacancies.by_collection(query.collection_id)
                if query.filters.matches(v)]
        return [VacancyView.of(v) for v in rows]
