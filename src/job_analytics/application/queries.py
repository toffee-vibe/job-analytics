"""Запросы: только чтение, без побочных эффектов."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain.vacancies.analysis import Analysis, deduplicate
from ..domain.vacancies.filters import AnalysisFilters
from dataclasses import replace

from .dto import AnalysisView, CollectionView, VacancyView
from .ports import CollectionRepository, RateProvider, VacancyRepository


@dataclass(frozen=True, slots=True)
class ListCollections:
    pass


@dataclass(slots=True)
class ListCollectionsHandler:
    collections: CollectionRepository

    def __call__(self, _: ListCollections) -> list[CollectionView]:
        counts = self.collections.counts()
        return [
            CollectionView.of(c, counts.get(c.id or 0, 0))
            for c in self.collections.all()
        ]


@dataclass(frozen=True, slots=True)
class SearchQuery:
    """Поиск по всему корпусу: текст, поля и фильтры."""

    text: str = ""
    fields: tuple[str, ...] = ("title", "description", "skills")
    filters: AnalysisFilters = AnalysisFilters()


def search_terms(text: str) -> tuple[str, ...]:
    """Слова запроса. Короткие тоже важны: «go», «c#», «1с» иначе теряются."""
    terms = []
    for word in (text or "").split():
        cleaned = word.strip(" ,.;:!?()[]{}<>\"'")
        if cleaned and any(char.isalnum() for char in cleaned):
            terms.append(cleaned)
    return tuple(dict.fromkeys(terms))


@dataclass(slots=True)
class SearchAnalysisHandler:
    vacancies: VacancyRepository
    rates: RateProvider

    def __call__(self, query: SearchQuery) -> AnalysisView:
        # в анализ навыки в SQL не пушим: фильтр до склейки теряет навыки и
        # зарплату второй копии дубля
        rows = self.vacancies.search(search_terms(query.text), query.fields)
        rows = [v.with_rub_salary(self.rates) for v in rows]
        unique, merged = deduplicate(rows)
        filtered = [v for v in unique if query.filters.matches(v)]
        view = AnalysisView.of(Analysis.build(filtered, dedupe=False))
        view.duplicates = merged
        return view


@dataclass(frozen=True, slots=True)
class SearchLinksQuery:
    text: str = ""
    fields: tuple[str, ...] = ("title", "description", "skills")
    filters: AnalysisFilters = AnalysisFilters()
    limit: int = 300
    offset: int = 0


@dataclass(slots=True)
class SearchLinksHandler:
    vacancies: VacancyRepository
    rates: RateProvider

    def __call__(self, query: SearchLinksQuery) -> list[VacancyView]:
        # фильтруем до пагинации: иначе «первые 300» могут не содержать совпадений
        rows = self.vacancies.search(
            search_terms(query.text), query.fields,
            skills=query.filters.skills, excluded_skills=query.filters.excluded_skills,
            companies=query.filters.companies,
            excluded_companies=query.filters.excluded_companies)
        rows = [v.with_rub_salary(self.rates) for v in rows]
        rows = [v for v in rows if query.filters.matches(v)]
        start = max(query.offset, 0)
        limit = max(0, min(query.limit, 5000))
        return [VacancyView.of(v) for v in rows[start:start + limit]]


@dataclass(frozen=True, slots=True)
class FacetsQuery:
    pass


@dataclass(slots=True)
class FacetsHandler:
    vacancies: VacancyRepository

    def __call__(self, _: FacetsQuery) -> dict:
        return self.vacancies.facets()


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
    rates: RateProvider

    def __call__(self, query: CollectionAnalysisQuery) -> AnalysisView | None:
        collection = self.collections.get(query.collection_id)
        if collection is None:
            return None
        rows = [v.with_rub_salary(self.rates)
                for v in self.vacancies.by_collection(query.collection_id)]
        # порог из формы сбора — значение по умолчанию, если клиент не задал свой
        filters = replace(
            query.filters,
            salary_from=(query.filters.salary_from if query.filters.salary_from is not None
                         else collection.salary_from),
            only_with_salary=(query.filters.only_with_salary
                              or collection.exclude_no_salary),
        )
        # сначала склейка, потом фильтры: у копий с разных площадок разные навыки
        unique, merged = deduplicate(rows)
        filtered = [v for v in unique if filters.matches(v)]
        view = CollectionView.of(collection, self.collections.count_vacancies(query.collection_id))
        result = AnalysisView.of(Analysis.build(filtered, dedupe=False), view)
        result.duplicates = merged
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
    rates: RateProvider

    def __call__(self, query: CollectionLinksQuery) -> list[VacancyView] | None:
        collection = self.collections.get(query.collection_id)
        if collection is None:
            return None
        rows = [v.with_rub_salary(self.rates)
                for v in self.vacancies.by_collection(query.collection_id)]
        filters = replace(
            query.filters,
            salary_from=(query.filters.salary_from if query.filters.salary_from is not None
                         else collection.salary_from),
            only_with_salary=(query.filters.only_with_salary
                              or collection.exclude_no_salary),
        )
        rows = [v for v in rows if filters.matches(v)]
        return [VacancyView.of(v) for v in rows]
