"""Сборка зависимостей через dishka: единственное место, где знают про всё."""
from __future__ import annotations

from dishka import Provider, Scope, provide
from sqlalchemy import Engine

from ..application.bus import CommandBus, QueryBus
from ..application.cancellation import CancellationRegistry
from ..application.collect import CollectVacancies
from ..application.commands import (
    DeleteCollection,
    DeleteCollectionHandler,
    StartCollection,
    StartCollectionHandler,
    UpdateTelegramSettings,
    UpdateTelegramSettingsHandler,
)
from ..application.ports import (
    CollectionRepository,
    RateProvider,
    SettingsRepository,
    TaskRunner,
    VacancyRepository,
)
from ..application.queries import (
    CollectionAnalysisHandler,
    CollectionAnalysisQuery,
    CollectionLinksHandler,
    CollectionLinksQuery,
    FacetsHandler,
    FacetsQuery,
    ListCollections,
    ListCollectionsHandler,
    SearchAnalysisHandler,
    SearchLinksHandler,
    SearchLinksQuery,
    SearchQuery,
    TelegramSettingsHandler,
    TelegramSettingsQuery,
)
from .persistence.sqlalchemy.engine import make_engine
from .persistence.sqlalchemy.repository import (
    SqlAlchemyCollectionRepository,
    SqlAlchemySettingsRepository,
    SqlAlchemyVacancyRepository,
)
from .enrichment import EnrichmentWorker
from .rates import RatesService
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

    @provide(provides=SettingsRepository)
    def settings(self, engine: Engine) -> SqlAlchemySettingsRepository:
        return SqlAlchemySettingsRepository(engine)

    @provide(provides=RateProvider)
    def rates(self) -> RatesService:
        return RatesService()


class ApplicationProvider(Provider):
    scope = Scope.APP

    @provide
    def runner(self) -> TaskRunner:
        return ThreadRunner()

    @provide
    def cancellation(self) -> CancellationRegistry:
        return CancellationRegistry()

    @provide
    def sources(self) -> dict:
        return SOURCES

    @provide
    def enrichment(self, vacancies: VacancyRepository,
                   collections: CollectionRepository) -> EnrichmentWorker:
        return EnrichmentWorker(vacancies, collections)

    @provide
    def collect(self, collections: CollectionRepository, vacancies: VacancyRepository,
                settings: SettingsRepository,
                cancellation: CancellationRegistry) -> CollectVacancies:
        return CollectVacancies(collections, vacancies, SOURCES, settings,
                                cancellation=cancellation)

    @provide
    def command_bus(
        self,
        collections: CollectionRepository,
        runner: TaskRunner,
        collect: CollectVacancies,
        settings: SettingsRepository,
        cancellation: CancellationRegistry,
    ) -> CommandBus:
        bus = CommandBus()
        bus.register(StartCollection, StartCollectionHandler(collections, runner, collect))
        bus.register(DeleteCollection, DeleteCollectionHandler(collections, cancellation))
        bus.register(UpdateTelegramSettings, UpdateTelegramSettingsHandler(settings))
        return bus

    @provide
    def query_bus(
        self,
        collections: CollectionRepository,
        vacancies: VacancyRepository,
        settings: SettingsRepository,
        rates: RateProvider,
    ) -> QueryBus:
        bus = QueryBus()
        bus.register(ListCollections, ListCollectionsHandler(collections))
        bus.register(CollectionAnalysisQuery,
                     CollectionAnalysisHandler(collections, vacancies, rates))
        bus.register(CollectionLinksQuery,
                     CollectionLinksHandler(collections, vacancies, rates))
        bus.register(TelegramSettingsQuery, TelegramSettingsHandler(settings))
        bus.register(SearchQuery, SearchAnalysisHandler(vacancies, rates))
        bus.register(FacetsQuery, FacetsHandler(vacancies))
        bus.register(SearchLinksQuery, SearchLinksHandler(vacancies, rates))
        return bus

    @provide
    def source_catalog(self) -> list[dict]:
        return available_sources()
