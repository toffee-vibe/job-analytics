"""Сборка зависимостей через dishka: единственное место, где знают про всё."""
from __future__ import annotations

from dishka import Provider, Scope, provide
from sqlalchemy import Engine

from ..application.bus import CommandBus, QueryBus
from ..application.collect import CollectVacancies
from ..application.commands import (
    DeleteCollection,
    DeleteCollectionHandler,
    StartCollection,
    StartCollectionHandler,
)
from ..application.ports import CollectionRepository, TaskRunner, VacancyRepository
from ..application.queries import (
    CollectionAnalysisHandler,
    CollectionAnalysisQuery,
    CollectionLinksHandler,
    CollectionLinksQuery,
    ListCollections,
    ListCollectionsHandler,
)
from .persistence.sqlalchemy.engine import make_engine
from .persistence.sqlalchemy.repository import (
    SqlAlchemyCollectionRepository,
    SqlAlchemyVacancyRepository,
)
from .runner import ThreadRunner
from .scrapers.registry import SOURCES, available_sources


class SettingsProvider(Provider):
    scope = Scope.APP

    def __init__(self, database_path: str) -> None:
        super().__init__()
        self._database_path = database_path

    @provide
    def settings_engine(self) -> Engine:
        return make_engine(self._database_path)


class StorageProvider(Provider):
    scope = Scope.APP

    @provide(provides=CollectionRepository)
    def collections(self, engine: Engine) -> SqlAlchemyCollectionRepository:
        return SqlAlchemyCollectionRepository(engine)

    @provide(provides=VacancyRepository)
    def vacancies(self, engine: Engine) -> SqlAlchemyVacancyRepository:
        return SqlAlchemyVacancyRepository(engine)


class ApplicationProvider(Provider):
    scope = Scope.APP

    @provide
    def runner(self) -> TaskRunner:
        return ThreadRunner()

    @provide
    def sources(self) -> dict:
        return SOURCES

    @provide
    def collect(self, collections: CollectionRepository, vacancies: VacancyRepository) -> CollectVacancies:
        return CollectVacancies(collections, vacancies, SOURCES)

    @provide
    def command_bus(
        self,
        collections: CollectionRepository,
        runner: TaskRunner,
        collect: CollectVacancies,
    ) -> CommandBus:
        bus = CommandBus()
        bus.register(StartCollection, StartCollectionHandler(collections, runner, collect))
        bus.register(DeleteCollection, DeleteCollectionHandler(collections))
        return bus

    @provide
    def query_bus(
        self,
        collections: CollectionRepository,
        vacancies: VacancyRepository,
    ) -> QueryBus:
        bus = QueryBus()
        bus.register(ListCollections, ListCollectionsHandler(collections))
        bus.register(CollectionAnalysisQuery, CollectionAnalysisHandler(collections, vacancies))
        bus.register(CollectionLinksQuery, CollectionLinksHandler(collections, vacancies))
        return bus

    @provide
    def source_catalog(self) -> list[dict]:
        return available_sources()
