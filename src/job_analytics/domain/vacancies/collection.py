"""Сбор вакансий — агрегат: сам управляет своим состоянием и статусами."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum

from ..errors import DomainError


class InvalidTransition(DomainError):
    pass


class CollectionStatus(str, Enum):
    NEW = "new"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"

    @property
    def label(self) -> str:
        return {
            CollectionStatus.NEW: "в очереди",
            CollectionStatus.RUNNING: "идёт",
            CollectionStatus.DONE: "готов",
            CollectionStatus.FAILED: "ошибка",
        }[self]


@dataclass(frozen=True, slots=True)
class Region:
    country: str
    name: str
    area: str | None = None


@dataclass(slots=True)
class Collection:
    query: str
    sources: tuple[str, ...]
    regions: tuple[Region, ...] = ()
    salary_from: int | None = None
    exclude_no_salary: bool = False
    id: int | None = None
    status: CollectionStatus = CollectionStatus.NEW
    progress: str = ""
    error: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.query.strip():
            raise DomainError("нужен текстовый запрос")
        if not self.sources:
            raise DomainError("не выбрана ни одна площадка")

    @property
    def countries(self) -> set[str]:
        return {r.country for r in self.regions}

    @property
    def areas(self) -> list[str]:
        return [r.area for r in self.regions if r.area]

    @property
    def title(self) -> str:
        names = ", ".join(r.name for r in self.regions[:3])
        return self.query + (" · " + names if names else "")

    def start(self) -> None:
        if self.status is not CollectionStatus.NEW:
            raise InvalidTransition("сбор уже начат")
        self.status = CollectionStatus.RUNNING
        self.progress = "старт"

    def report(self, message: str) -> None:
        if self.status is not CollectionStatus.RUNNING:
            raise InvalidTransition("сбор не идёт")
        self.progress = message

    def finish(self, error: str | None = None) -> None:
        if self.status is CollectionStatus.DONE:
            return
        self.status = CollectionStatus.DONE
        self.error = error
        self.finished_at = datetime.now(timezone.utc)
        self.progress = self.progress or "готово"

    def fail(self, error: str) -> None:
        self.status = CollectionStatus.FAILED
        self.error = error
        self.finished_at = datetime.now(timezone.utc)
