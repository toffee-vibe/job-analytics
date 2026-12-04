"""Команды: изменения состояния."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain.vacancies.collection import Collection, Region
from .cancellation import CancellationRegistry
from .collect import CollectVacancies
from .ports import CollectionRepository, TaskRunner


@dataclass(frozen=True, slots=True)
class StartCollection:
    query: str
    sources: tuple[str, ...]
    regions: tuple[Region, ...] = ()
    salary_from: int | None = None
    exclude_no_salary: bool = False


@dataclass(slots=True)
class StartCollectionHandler:
    collections: CollectionRepository
    runner: TaskRunner
    job: CollectVacancies

    def __call__(self, command: StartCollection) -> int:
        collection = Collection(
            query=command.query.strip(),
            sources=tuple(command.sources),
            regions=tuple(command.regions),
            salary_from=command.salary_from,
            exclude_no_salary=command.exclude_no_salary,
        )
        saved = self.collections.add(collection)
        assert saved.id is not None
        collection_id = saved.id
        self.runner.submit(lambda: self.job(collection_id))
        return collection_id


@dataclass(frozen=True, slots=True)
class UpdateTelegramSettings:
    """Пользователь задаёт свои каналы и шаблон разбора поста."""

    channels: tuple[str, ...]
    template: str = ""


@dataclass(slots=True)
class UpdateTelegramSettingsHandler:
    settings: object  # SettingsRepository

    def __call__(self, command: UpdateTelegramSettings) -> None:
        self.settings.set("telegram_channels", ",".join(c.strip() for c in command.channels))
        self.settings.set("telegram_template", command.template.strip())


@dataclass(frozen=True, slots=True)
class DeleteCollection:
    collection_id: int


@dataclass(slots=True)
class DeleteCollectionHandler:
    collections: CollectionRepository
    cancellation: CancellationRegistry | None = None

    def __call__(self, command: DeleteCollection) -> bool:
        if self.cancellation is not None:
            # сначала просим сбор остановиться, чтобы он не дописал вакансии
            self.cancellation.cancel(command.collection_id)
        return self.collections.delete(command.collection_id)
