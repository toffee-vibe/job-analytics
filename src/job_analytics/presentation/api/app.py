"""FastAPI-слой: тонкие ручки, вся логика в сценариях."""
from __future__ import annotations

import json
from dataclasses import asdict

from dishka.integrations.fastapi import FromDishka, inject
from fastapi import APIRouter, FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from ...application.bus import CommandBus, QueryBus
from ...application.commands import (
    DeleteCollection,
    StartCollection,
    UpdateTelegramSettings,
)
from ...application.queries import (
    CollectionAnalysisQuery,
    CollectionLinksQuery,
    FacetsQuery,
    ListCollections,
    SearchLinksQuery,
    SearchQuery,
    TelegramSettingsQuery,
)
from ... import __version__
from ...application.ports import CollectionRepository
from ...domain.errors import DomainError
from ...domain.vacancies.collection import Region
from ...domain.vacancies.filters import AnalysisFilters


class RegionModel(BaseModel):
    country: str = "RU"
    name: str = Field(min_length=1, max_length=100)
    area: str | None = None


class TelegramSettingsModel(BaseModel):
    channels: list[str] = Field(default_factory=list)
    template: str = ""


class StartCollectionRequest(BaseModel):
    query: str = Field(min_length=1, max_length=200)
    sources: list[str] = Field(min_length=1)
    regions: list[RegionModel] = Field(default_factory=list)
    salary_from: int | None = Field(default=None, ge=0)
    exclude_no_salary: bool = False

    @field_validator("query")
    @classmethod
    def _query_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("запрос не может быть пустым")
        return cleaned

    @field_validator("sources")
    @classmethod
    def _unique_sources(cls, value: list[str]) -> list[str]:
        unique = list(dict.fromkeys(value))
        if not unique:
            raise ValueError("выберите хотя бы одну площадку")
        return unique


def build_filters(
    salary_from: int | None = None,
    salary_to: int | None = None,
    only_with_salary: bool = False,
    only_with_email: bool = False,
    q: str = "",
    skill: list[str] | None = None,
    no_skill: list[str] | None = None,
    company: list[str] | None = None,
    no_company: list[str] | None = None,
) -> AnalysisFilters:
    return AnalysisFilters(
        salary_from=salary_from, salary_to=salary_to,
        only_with_salary=only_with_salary, only_with_email=only_with_email,
        query=q.strip()[:200],
        skills=tuple(skill or ()), excluded_skills=tuple(no_skill or ()),
        companies=tuple(company or ()), excluded_companies=tuple(no_company or ()),
    )


def create_app() -> FastAPI:
    app = FastAPI(title="job-analytics", version=__version__)

    @app.exception_handler(DomainError)
    async def domain_error_handler(_request, exc: DomainError):  # noqa: ANN001
        return JSONResponse(status_code=422, content={"detail": str(exc)})
    api = APIRouter(prefix="/api")

    @api.get("/sources")
    @inject
    async def sources(catalog: FromDishka[list[dict]]) -> list[dict]:
        return catalog

    @api.get("/collections")
    @inject
    async def collections(bus: FromDishka[QueryBus]) -> list[dict]:
        return [asdict(v) for v in bus.dispatch(ListCollections())]

    @api.get("/collections/{collection_id}")
    @inject
    async def analysis(
        collection_id: int,
        bus: FromDishka[QueryBus],
        salary_from: int | None = None,
        salary_to: int | None = None,
        only_with_salary: bool = False,
        only_with_email: bool = False,
        q: str = "",
        skill: list[str] = Query(default_factory=list),
        no_skill: list[str] = Query(default_factory=list),
        company: list[str] = Query(default_factory=list),
        no_company: list[str] = Query(default_factory=list),
    ) -> dict:
        filters = build_filters(salary_from, salary_to, only_with_salary, only_with_email, q,
                                skill, no_skill, company, no_company)
        view = bus.dispatch(CollectionAnalysisQuery(collection_id, filters))
        if view is None:
            raise HTTPException(status_code=404, detail="сбор не найден")
        return asdict(view)

    @api.get("/collections/{collection_id}/links")
    @inject
    async def links(
        collection_id: int,
        bus: FromDishka[QueryBus],
        salary_from: int | None = None,
        salary_to: int | None = None,
        only_with_salary: bool = False,
        only_with_email: bool = False,
        q: str = "",
        skill: list[str] = Query(default_factory=list),
        no_skill: list[str] = Query(default_factory=list),
        company: list[str] = Query(default_factory=list),
        no_company: list[str] = Query(default_factory=list),
    ) -> list[dict]:
        filters = build_filters(salary_from, salary_to, only_with_salary, only_with_email, q,
                                skill, no_skill, company, no_company)
        rows = bus.dispatch(CollectionLinksQuery(collection_id, filters))
        if rows is None:
            raise HTTPException(status_code=404, detail="сбор не найден")
        return [asdict(v) for v in rows]

    @api.post("/collections", status_code=201)
    @inject
    async def start(payload: StartCollectionRequest, bus: FromDishka[CommandBus],
                    catalog: FromDishka[list[dict]]) -> dict:
        known = {item["key"] for item in catalog}
        unknown = [key for key in payload.sources if key not in known]
        if unknown:
            raise HTTPException(status_code=422, detail=f"неизвестные площадки: {', '.join(unknown)}")
        collection_id = bus.dispatch(StartCollection(
            query=payload.query.strip(),
            sources=tuple(payload.sources),
            regions=tuple(Region(r.country, r.name, r.area) for r in payload.regions),
            salary_from=payload.salary_from,
            exclude_no_salary=payload.exclude_no_salary,
        ))
        return {"id": collection_id}

    @api.delete("/collections/{collection_id}")
    @inject
    async def remove(collection_id: int, bus: FromDishka[CommandBus],
                     collections: FromDishka[CollectionRepository]) -> dict:
        if not bus.dispatch(DeleteCollection(collection_id)):
            if collections.get(collection_id) is not None:
                raise HTTPException(status_code=409, detail="сбор ещё идёт")
            raise HTTPException(status_code=404, detail="сбор не найден")
        return {"deleted": collection_id}

    @api.get("/search")
    @inject
    async def search(
        bus: FromDishka[QueryBus],
        q: str = "",
        inside: list[str] = Query(default_factory=lambda: ["title", "description", "skills"],
                                  alias="in"),
        salary_from: int | None = None,
        salary_to: int | None = None,
        only_with_salary: bool = False,
        only_with_email: bool = False,
        skill: list[str] = Query(default_factory=list),
        no_skill: list[str] = Query(default_factory=list),
        company: list[str] = Query(default_factory=list),
        no_company: list[str] = Query(default_factory=list),
    ) -> dict:
        filters = build_filters(salary_from, salary_to, only_with_salary, only_with_email, "",
                                skill, no_skill, company, no_company)
        view = bus.dispatch(SearchQuery(text=q, fields=tuple(inside), filters=filters))
        return asdict(view)

    @api.get("/search/links")
    @inject
    async def search_links(
        bus: FromDishka[QueryBus],
        q: str = "",
        inside: list[str] = Query(default_factory=lambda: ["title", "description", "skills"],
                                  alias="in"),
        salary_from: int | None = None,
        salary_to: int | None = None,
        only_with_salary: bool = False,
        only_with_email: bool = False,
        skill: list[str] = Query(default_factory=list),
        no_skill: list[str] = Query(default_factory=list),
        company: list[str] = Query(default_factory=list),
        no_company: list[str] = Query(default_factory=list),
        limit: int = 1000,
        offset: int = 0,
    ) -> list[dict]:
        filters = build_filters(salary_from, salary_to, only_with_salary, only_with_email, "",
                                skill, no_skill, company, no_company)
        rows = bus.dispatch(SearchLinksQuery(text=q, fields=tuple(inside), filters=filters,
                                             limit=max(1, min(limit, 5000)),
                                             offset=max(offset, 0)))
        return [asdict(v) for v in rows]

    @api.get("/facets")
    @inject
    async def facets(bus: FromDishka[QueryBus]) -> dict:
        return bus.dispatch(FacetsQuery())

    @api.get("/settings/telegram")
    @inject
    async def get_telegram(bus: FromDishka[QueryBus]) -> dict:
        return bus.dispatch(TelegramSettingsQuery())

    @api.put("/settings/telegram")
    @inject
    async def put_telegram(payload: TelegramSettingsModel,
                           bus: FromDishka[CommandBus]) -> dict:
        if payload.template.strip():
            try:
                parsed = json.loads(payload.template)
            except ValueError as exc:
                raise HTTPException(status_code=422,
                                    detail="шаблон должен быть JSON") from exc
            if not isinstance(parsed, dict):
                raise HTTPException(status_code=422, detail="шаблон должен быть объектом")
        bus.dispatch(UpdateTelegramSettings(tuple(payload.channels), payload.template))
        return {"ok": True}

    app.include_router(api)
    return app
