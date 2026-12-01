"""Точка сборки: здесь и только здесь знают про все слои."""
from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

from .application.bus import Bus
from .application.collect import CollectVacancies
from .application.commands import (
    DeleteCollection,
    DeleteCollectionHandler,
    StartCollection,
    StartCollectionHandler,
)
from .application.queries import (
    CollectionAnalysisHandler,
    CollectionAnalysisQuery,
    CollectionLinksHandler,
    CollectionLinksQuery,
    ListCollections,
    ListCollectionsHandler,
)
from .infrastructure.persistence.sqlite.repository import (
    SqliteCollectionRepository,
    SqliteDatabase,
    SqliteVacancyRepository,
)
from .infrastructure.scrapers.registry import SOURCES, available_sources


class ThreadRunner:
    def submit(self, job) -> None:  # noqa: ANN001
        threading.Thread(target=job, daemon=True).start()


@dataclass(slots=True)
class Container:
    commands: Bus
    queries: Bus
    sources: list[dict]
    static_dir: Path


def build(database_path: str = "data/app.db") -> Container:
    database = SqliteDatabase(database_path)
    collections = SqliteCollectionRepository(database)
    vacancies = SqliteVacancyRepository(database)

    collect = CollectVacancies(collections, vacancies, SOURCES)

    commands = (
        Bus()
        .register(StartCollection, StartCollectionHandler(collections, ThreadRunner(), collect))
        .register(DeleteCollection, DeleteCollectionHandler(collections, vacancies))
    )
    queries = (
        Bus()
        .register(ListCollections, ListCollectionsHandler(collections))
        .register(CollectionAnalysisQuery, CollectionAnalysisHandler(collections, vacancies))
        .register(CollectionLinksQuery, CollectionLinksHandler(collections, vacancies))
    )

    static_dir = Path(__file__).parent / "presentation" / "web"
    return Container(commands, queries, available_sources(), static_dir)
