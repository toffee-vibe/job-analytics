"""NiceGUI-интерфейс.

Состояние живёт в адресе страницы: ссылку можно переслать, вкладки открывать
новой вкладкой браузера. Анализ и ссылки считаются по всему собранному корпусу,
а не по одному сбору.
"""
from __future__ import annotations

import json
import math
import re
import time
from urllib.parse import urlencode

from fastapi import Request
from nicegui import ui

from ...application.bus import CommandBus, QueryBus
from ...application.ports import CollectionRepository
from ...application.commands import (
    DeleteCollection,
    StartCollection,
    UpdateTelegramSettings,
)
from ...application.queries import (
    FacetsQuery,
    ListCollections,
    SearchLinksQuery,
    SearchQuery,
    TelegramSettingsQuery,
)
from ...domain.vacancies.collection import Region
from ...domain.vacancies.filters import AnalysisFilters

COUNTRIES = {"RU": "Россия", "RS": "Сербия", "TR": "Турция", "EU": "Европа", "AM": "Америка"}
SOURCE_COUNTRIES = {**COUNTRIES, "GLOBAL": "Мир"}
CITIES = {"1": "Москва", "2": "Санкт-Петербург", "3": "Екатеринбург", "4": "Новосибирск",
          "88": "Казань", "66": "Нижний Новгород", "53": "Краснодар", "76": "Ростов-на-Дону"}
TABS = (("collect", "Сбор"), ("analysis", "Анализ"), ("links", "Ссылки"),
        ("settings", "Настройки"))
FIELDS = (("title", "название"), ("description", "описание"), ("skills", "навыки"))
ALL_FIELDS = tuple(key for key, _ in FIELDS)


PERIOD_SUFFIX = {"month": "₽/мес", "year": "₽/год", "hour": "₽/час", "day": "₽/день"}
CURRENCY_MARK = {"USD": "$", "EUR": "€", "UZS": "сум", "KZT": "₸", "TRY": "₺",
                 "RSD": "RSD", "GEL": "₾", "BYN": "Br", "OTHER": ""}


def _number(value) -> str:  # noqa: ANN001
    return f"{round(value):,}".replace(",", " ")


def money(value, period: str = "month") -> str:  # noqa: ANN001
    if value is None:
        return "—"
    return _number(value) + " " + PERIOD_SUFFIX.get(period, "₽")


def salary_text(item) -> str:  # noqa: ANN001
    """Вилка с валютой и периодом: «100 000 – 150 000 ₽/мес»."""
    low, high = item.salary_min, item.salary_max
    if low is None and high is None:
        return "—"
    mark = CURRENCY_MARK.get(item.currency, item.currency)
    suffix = PERIOD_SUFFIX.get(item.period, "") if item.currency == "RUB" else mark
    if low is not None and high is not None and low != high:
        return f"{_number(low)} – {_number(high)} {suffix}".strip()
    return f"{_number(low if low is not None else high)} {suffix}".strip()


def region_options() -> dict[str, str]:
    options = {code: name for code, name in COUNTRIES.items() if code != "RU"}
    options = {"RU": "Россия", **options}
    options.update({f"RU:{area}": f"Россия · {name}" for area, name in CITIES.items()})
    return options


def parse_regions(keys: list[str]) -> tuple[Region, ...]:
    regions = []
    for key in keys:
        code, _, area = key.partition(":")
        regions.append(Region(code, CITIES.get(area, COUNTRIES.get(code, code)), area or None))
    return tuple(regions)


def as_int(value) -> int | None:  # noqa: ANN001
    """NiceGUI отдаёт числа как float: «300000.0» тоже должно стать 300000."""
    if value in (None, ""):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return int(number)


_auto_collect_guard: dict[str, float] = {}


def build_url(state: dict, **changes) -> str:
    """Собирает адрес страницы: состояние интерфейса живёт в query-параметрах."""
    merged = {**state, **changes}
    data: list[tuple[str, str]] = [("tab", merged["tab"])]
    if merged["q"]:
        data.append(("q", merged["q"]))
    for field in merged["inside"]:
        data.append(("in", field))
    for key in ("salary_from", "salary_to"):
        number = as_int(merged.get(key))
        if number is not None:
            data.append((key, str(number)))
    if merged["only_salary"]:
        data.append(("only_salary", "1"))
    for key, param in (("skills", "skill"), ("no_skills", "no_skill"),
                       ("companies", "company"), ("no_companies", "no_company")):
        for value in merged.get(key) or ():
            if value:
                data.append((param, value))
    return "/?" + urlencode(data)


def register_ui(app, container) -> None:  # noqa: ANN001
    def queries() -> QueryBus:
        return container.get(QueryBus)

    def commands() -> CommandBus:
        return container.get(CommandBus)

    @ui.page("/", title="job-analytics", language="ru")
    def index_page(request: Request) -> None:
        params = request.query_params
        requested_tab = params.get("tab", "analysis")
        state = {
            "tab": requested_tab if requested_tab in dict(TABS) else "analysis",
            "q": (params.get("q") or "").strip()[:200],
            "inside": [field for field in params.getlist("in") if field in ALL_FIELDS]
                      or list(ALL_FIELDS),
            "salary_from": params.get("salary_from") or "",
            "salary_to": params.get("salary_to") or "",
            "only_salary": params.get("only_salary") == "1",
            "skills": list(params.getlist("skill")),
            "no_skills": list(params.getlist("no_skill")),
            "companies": list(params.getlist("company")),
            "no_companies": list(params.getlist("no_company")),
        }

        def make_url(**changes) -> str:
            return build_url(state, **changes)

        salary_from = as_int(state["salary_from"])
        salary_to = as_int(state["salary_to"])
        bounds_broken = (salary_from is not None and salary_to is not None
                         and salary_from > salary_to)
        if bounds_broken:
            salary_from, salary_to = None, None
            state["salary_from"] = state["salary_to"] = ""
        filters = AnalysisFilters(
            salary_from=salary_from,
            salary_to=salary_to,
            only_with_salary=state["only_salary"],
            skills=tuple(state["skills"]),
            excluded_skills=tuple(state["no_skills"]),
            companies=tuple(state["companies"]),
            excluded_companies=tuple(state["no_companies"]),
        )
        q = state["q"]
        inside = tuple(state["inside"])

        with ui.header().classes("items-center justify-between"):
            ui.label("job-analytics").classes("text-xl font-semibold")
            with ui.row().classes("gap-1"):
                for key, title in TABS:
                    link = ui.link(title, make_url(tab=key)).classes(
                        "px-4 py-2 rounded no-underline text-white/80 hover:bg-white/10")
                    if key == state["tab"]:
                        link.classes("bg-white/20 text-white")

        with ui.column().classes("w-full max-w-6xl mx-auto gap-4 p-4"):
            if bounds_broken:
                ui.label("Зарплата «от» больше, чем «до» — фильтр сброшен") \
                    .classes("text-negative text-sm")
            if state["tab"] == "collect":
                _collect_panel(container, queries, commands, q, make_url)
            elif state["tab"] == "settings":
                _settings_panel(queries, commands)
            else:
                _search_panel(container, queries, commands, q, inside, filters,
                              make_url, as_links=state["tab"] == "links")

    def _collect_panel(container, queries, commands, q, make_url) -> None:  # noqa: ANN001
        catalog = container.get(list[dict])

        @ui.refreshable
        def collection_list() -> None:
            try:
                items = queries().dispatch(ListCollections())
            except Exception:  # noqa: BLE001
                ui.label("Список сборов недоступен — возможно, обновилась база") \
                    .classes("text-negative")
                return
            if not items:
                ui.label("Пока пусто.").classes("opacity-60")
                return
            for item in items:
                with ui.card().classes("w-full"):
                    with ui.row().classes("items-center justify-between w-full"):
                        ui.label(item.title).classes("font-medium")
                        with ui.row().classes("items-center gap-2"):
                            ui.badge(item.status)
                            ui.label(f"{item.found} вакансий").classes("text-sm opacity-70")
                            ui.button(icon="delete", on_click=lambda i=item: _remove(i.id)) \
                                .props("flat dense color=negative aria-label=Удалить сбор")
                    if item.progress:
                        ui.label(item.progress).classes("text-xs opacity-60")
                    if item.error:
                        with ui.row().classes("items-center gap-3"):
                            ui.label(item.error[:300]).classes("text-xs text-negative")
                            ui.button("Повторить", on_click=lambda i=item: _retry(i)) \
                                .props("flat dense")
                

        def _remove(collection_id: int) -> None:
            if not commands().dispatch(DeleteCollection(collection_id)):
                ui.notify("Идущий сбор удалить нельзя — дождитесь окончания",
                          type="warning")
                return
            collection_list.refresh()

        def _retry(item) -> None:  # noqa: ANN001
            commands().dispatch(StartCollection(
                query=item.query, sources=tuple(item.sources), regions=(),
                salary_from=item.salary_from, exclude_no_salary=item.exclude_no_salary))
            ui.notify("Сбор перезапущен", type="positive")
            collection_list.refresh()

        with ui.card().classes("w-full"):
            query = ui.input("Текстовый запрос", value=q).classes("w-full")
            with ui.row().classes("items-end gap-4"):
                salary = ui.number("Зарплата от, ₽", min=0, step=10000).classes("w-48")
                only_salary = ui.switch("Только с зарплатой")
            regions = ui.select(region_options(), multiple=True, label="Откуда собирать") \
                .props("use-chips outlined").classes("w-full")
            sources = ui.select(
                {s["key"]: f"{s['name']} · {SOURCE_COUNTRIES.get(s['country'], s['country'])}"
                 for s in catalog}, multiple=True, label="Площадки",
                value=[s["key"] for s in catalog]).props("use-chips outlined").classes("w-full")

            def start() -> None:
                if not (query.value or "").strip():
                    ui.notify("Нужен текстовый запрос", type="warning")
                    return
                if not sources.value:
                    ui.notify("Выберите хотя бы одну площадку", type="warning")
                    return
                commands().dispatch(StartCollection(
                    query=query.value.strip(),
                    sources=tuple(sources.value or ()),
                    regions=parse_regions(list(regions.value or [])),
                    salary_from=int(salary.value) if salary.value else None,
                    exclude_no_salary=only_salary.value,
                ))
                ui.notify("Сбор запущен", type="positive")
                ui.navigate.to(make_url(tab="collect", q=query.value.strip()))

            ui.button("Начать", on_click=start).props("color=primary")

        ui.timer(2.0, collection_list.refresh)
        collection_list()

    def _settings_panel(queries, commands) -> None:  # noqa: ANN001
        settings = queries().dispatch(TelegramSettingsQuery())
        with ui.card().classes("w-full"):
            ui.label("Telegram").classes("font-semibold")
            ui.label("Каналы через запятую: forpython, @my_channel, https://t.me/s/name") \
                .classes("text-xs opacity-60")
            channels = ui.input("Каналы", value=", ".join(settings["channels"])).classes("w-full")
            ui.label("Шаблон разбора поста — JSON с регулярками title / company / salary / "
                     "region / skills (навыки опциональны)") \
                .classes("text-xs opacity-60")
            template = ui.textarea("Шаблон", value=settings["template"]).classes("w-full")
            ui.label('пример: {"title": "^(.+)", "salary": "Зарплата[:\\\\s]*(.+)", '
                     '"skills": "(Python|Django|SQL)"}').classes("text-xs opacity-60 font-mono")

            def save() -> None:
                raw = (template.value or "").strip()
                if raw:
                    try:
                        parsed = json.loads(raw)
                    except ValueError:
                        ui.notify("Шаблон должен быть JSON", type="negative")
                        return
                    if not isinstance(parsed, dict):
                        ui.notify("Шаблон должен быть объектом JSON", type="negative")
                        return
                    for key, pattern in parsed.items():
                        if key in ("skills", "tags") or not isinstance(pattern, str):
                            continue
                        try:
                            re.compile(pattern)
                        except re.error as exc:
                            ui.notify(f"Регулярка «{key}» битая: {exc}", type="negative")
                            return
                commands().dispatch(UpdateTelegramSettings(
                    channels=tuple(c.strip() for c in (channels.value or "").split(",") if c.strip()),
                    template=template.value or "",
                ))
                ui.notify("Сохранено", type="positive")

            ui.button("Сохранить", on_click=save).props("color=primary")

    def _search_panel(container, queries, commands, q, inside, filters, make_url,
                      as_links: bool) -> None:  # noqa: ANN001
        data = queries().dispatch(FacetsQuery())
        skill_options = data.get("skills", [])
        company_options = data.get("companies", [])

        with ui.card().classes("w-full"):
            with ui.row().classes("items-end gap-4 w-full"):
                text = ui.input("Поиск по корпусу", value=q).classes("flex-1")
                fields = ui.select({key: label for key, label in FIELDS}, multiple=True,
                                   label="Где искать", value=list(inside)) \
                    .props("use-chips outlined").classes("w-72")
            with ui.row().classes("items-end gap-4"):
                salary_from = ui.number("Зарплата от", value=filters.salary_from,
                                        min=0).classes("w-40")
                salary_to = ui.number("Зарплата до", value=filters.salary_to,
                                      min=0).classes("w-40")
                only_salary = ui.switch("Только с зарплатой", value=filters.only_with_salary)
            ui.label("вилка вакансии должна целиком попадать в диапазон") \
                .classes("text-xs opacity-60")
            with ui.row().classes("items-end gap-4 w-full"):
                skills = ui.select(skill_options, multiple=True, label="Навыки: только с",
                                   value=list(filters.skills),
                                   new_value_mode="add-unique") \
                    .props("use-chips outlined").classes("flex-1")
                no_skills = ui.select(skill_options, multiple=True, label="Навыки: исключить",
                                      value=list(filters.excluded_skills),
                                      new_value_mode="add-unique") \
                    .props("use-chips outlined").classes("flex-1")
            with ui.row().classes("items-end gap-4 w-full"):
                companies = ui.select(company_options, multiple=True, label="Компании: только",
                                      value=list(filters.companies),
                                      new_value_mode="add-unique") \
                    .props("use-chips outlined").classes("flex-1")
                no_companies = ui.select(company_options, multiple=True,
                                         label="Компании: исключить",
                                         value=list(filters.excluded_companies),
                                         new_value_mode="add-unique") \
                    .props("use-chips outlined").classes("flex-1")

            def apply() -> None:
                if not fields.value:
                    ui.notify("Выберите, где искать: название, описание или навыки",
                              type="warning")
                    return
                ui.navigate.to(make_url(
                    tab="links" if as_links else "analysis",
                    q=text.value or "",
                    inside=list(fields.value or []),
                    salary_from=salary_from.value or "",
                    salary_to=salary_to.value or "",
                    only_salary=bool(only_salary.value),
                    skills=list(skills.value or []),
                    no_skills=list(no_skills.value or []),
                    companies=list(companies.value or []),
                    no_companies=list(no_companies.value or []),
                ))

            ui.button("Применить", on_click=apply).props("color=primary")

        if as_links:
            rows = queries().dispatch(SearchLinksQuery(text=q, fields=inside, filters=filters,
                                                       limit=300))
            if len(rows) >= 300:
                ui.label("показаны первые 300 — сузьте запрос или фильтры") \
                    .classes("text-sm text-orange")
            ui.label(f"{len(rows)} вакансий").classes("text-sm opacity-60")
            table = ui.table(
                columns=[{"name": "title", "label": "Вакансия", "field": "title", "align": "left"},
                         {"name": "date", "label": "Опубликована", "field": "date", "align": "left"},
                         {"name": "salary", "label": "Зарплата", "field": "salary", "align": "left"},
                         {"name": "company", "label": "Компания", "field": "company", "align": "left"},
                         {"name": "source", "label": "Источник", "field": "source", "align": "left"},
                         {"name": "email", "label": "Почта", "field": "email", "align": "left"},
                         {"name": "url", "label": "Ссылка", "field": "url", "align": "left"}],
                rows=[{"title": v.title, "date": v.published_at or "—",
                       "salary": salary_text(v),
                       "company": v.company or "—", "source": v.source,
                       "email": v.email or "—", "url": v.url} for v in rows],
                pagination=25,
            )
            table.classes("w-full")
            table.props("dense")
            table.add_slot("body-cell-url",
                           '<q-td :props="props">'
                           '<a :href="props.value" target="_blank" rel="noopener noreferrer">'
                           "открыть</a></q-td>")
            return

        if not q:
            ui.label("Введите запрос — анализ считается по всему собранному корпусу") \
                .classes("text-sm opacity-70")
            return
        view = queries().dispatch(SearchQuery(text=q, fields=inside, filters=filters))
        if not view.count:
            # «нет данных» проверяем без фильтров: иначе пустая выборка из-за
            # навыка или зарплаты запускала бы полный сбор по всем площадкам
            bare = queries().dispatch(SearchQuery(text=q, fields=inside))
            if not bare.count:
                _auto_collect(container, queries, commands, q)
            else:
                ui.label("Под фильтры ничего не подошло — ослабьте условия") \
                    .classes("text-sm opacity-70")
                return

        with ui.row().classes("gap-4"):
            for label, value in (("минимум", view.salary["min"]), ("медиана", view.salary["median"]),
                                 ("средняя", view.salary["mean"]), ("максимум", view.salary["max"])):
                with ui.card().classes("min-w-40"):
                    ui.label(label).classes("text-xs uppercase opacity-60")
                    ui.label(money(value)).classes("text-xl font-semibold")
        ui.label(f"в выборке {view.count} · с зарплатой {view.with_salary}"
                 + (f" · склеено дублей {view.duplicates}" if view.duplicates else "")) \
            .classes("text-xs opacity-60")
        coverage = (f"навыки: {view.with_skills} из {view.count} — остальные догружаются в фоне"
                    if view.with_skills < view.count else "навыки: все вакансии разобраны")
        ui.label(coverage + " · валюта пересчитана в рубли по курсу ЦБ") \
            .classes("text-xs opacity-60")

        with ui.row().classes("w-full gap-4 items-start"):
            with ui.card().classes("flex-1"):
                ui.label("Навыки").classes("font-semibold")
                top = max((s["count"] for s in view.skills), default=1)
                for item in view.skills[:20]:
                    with ui.row().classes("items-center gap-2 w-full no-wrap"):
                        ui.link(item["name"], make_url(tab="links", skills=[item["name"]])) \
                            .classes("w-48 no-underline")
                        ui.linear_progress(value=item["count"] / top,
                                           show_value=False).classes("flex-1")
                        ui.label(str(item["count"])).classes("w-12 text-right")
            with ui.card().classes("flex-1"):
                ui.label("Компании").classes("font-semibold")
                top = max((c["count"] for c in view.companies), default=1)
                for item in view.companies[:20]:
                    with ui.row().classes("items-center gap-2 w-full no-wrap"):
                        ui.link(item["name"], make_url(tab="links",
                                                       companies=[item["name"]])) \
                            .classes("w-48 truncate no-underline")
                        ui.linear_progress(value=item["count"] / top,
                                           show_value=False).classes("flex-1")
                        ui.label(str(item["count"])).classes("w-12 text-right")

    _auto_started: dict[str, float] = {}

    def _auto_collect(container, queries, commands, q) -> None:  # noqa: ANN001
        """Пришли по ссылке, а данных нет — запускаем сбор.

        Защита от побочных эффектов: только осмысленный запрос, только если
        ничего не собирается, и не чаще раза в 10 минут на запрос.
        """
        normalized = (q or "").strip().casefold()
        if len(normalized) < 3:
            return
        last = _auto_collect_guard.get(normalized, 0.0)
        if time.monotonic() - last < 600:
            return
        collections = container.get(CollectionRepository)
        try:
            if collections.has_running():
                ui.notify("Сбор уже идёт — дождитесь окончания", type="info")
                return
            existing = queries().dispatch(ListCollections())
        except Exception:  # noqa: BLE001
            return
        if any(collection.query.strip().casefold() == normalized for collection in existing):
            return
        _auto_collect_guard[normalized] = time.monotonic()
        sources = tuple(item["key"] for item in container.get(list[dict]))
        commands().dispatch(StartCollection(
            query=q.strip(), sources=sources, regions=(), salary_from=None,
            exclude_no_salary=False))
        ui.notify(f"Данных по «{q}» нет — запустил сбор", type="info")
