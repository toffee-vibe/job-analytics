"""Транспортные модели для веба. Домен наружу не протекает."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain.vacancies.analysis import Analysis
from ..domain.vacancies.collection import Collection
from ..domain.vacancies.vacancy import Vacancy


@dataclass(slots=True)
class CollectionView:
    id: int
    title: str
    query: str
    status: str
    progress: str
    error: str | None
    found: int
    created_at: str | None
    finished_at: str | None
    sources: tuple[str, ...] = ()
    regions: tuple[str, ...] = ()
    salary_from: int | None = None
    exclude_no_salary: bool = False

    @classmethod
    def of(cls, collection: Collection, found: int) -> "CollectionView":
        return cls(
            id=collection.id or 0,
            title=collection.title,
            query=collection.query,
            status=collection.status.value,
            progress=collection.progress,
            error=collection.error,
            found=found,
            created_at=collection.created_at.isoformat() if collection.created_at else None,
            finished_at=collection.finished_at.isoformat() if collection.finished_at else None,
            sources=tuple(collection.sources),
            regions=tuple(region.name for region in collection.regions),
            salary_from=collection.salary_from,
            exclude_no_salary=collection.exclude_no_salary,
        )


@dataclass(slots=True)
class VacancyView:
    source: str
    url: str
    title: str
    company: str
    salary_min: int | None
    salary_max: int | None
    currency: str
    email: str | None
    region: str | None
    skills: list[str]
    published_at: str | None
    period: str = "month"

    @classmethod
    def of(cls, vacancy: Vacancy) -> "VacancyView":
        return cls(
            source=vacancy.source, url=vacancy.url, title=vacancy.title,
            company=vacancy.company.name,
            salary_min=vacancy.salary.min, salary_max=vacancy.salary.max,
            currency=vacancy.salary.currency.value, email=vacancy.email,
            period=vacancy.salary.period.value,
            region=vacancy.region, skills=vacancy.skills.as_list(),
            published_at=vacancy.published_at.date().isoformat() if vacancy.published_at else None,
        )


@dataclass(slots=True)
class AnalysisView:
    collection: CollectionView | None
    count: int
    with_salary: int
    salary: dict
    skills: list[dict]
    companies: list[dict]
    sources: dict
    duplicates: int
    with_skills: int = 0
    with_details: int = 0
    relevance: float | None = None

    @classmethod
    def of(cls, analysis: Analysis, collection: CollectionView | None = None) -> "AnalysisView":
        s = analysis.salary
        return cls(
            collection=collection,
            count=len(analysis.vacancies),
            with_salary=s.count,
            salary={
                "min": s.minimum, "max": s.maximum, "mean": s.mean,
                "median": s.median, "p10": s.p10, "p25": s.p25,
                "p75": s.p75, "p90": s.p90,
            },
            skills=[{"name": c.name, "count": c.count} for c in analysis.skills],
            companies=[{"name": c.name, "count": c.count} for c in analysis.companies],
            sources={c.name: c.count for c in analysis.sources},
            duplicates=analysis.duplicates,
            with_skills=sum(1 for v in analysis.vacancies if v.skills.as_list()),
            with_details=sum(1 for v in analysis.vacancies if v.description),
        )
