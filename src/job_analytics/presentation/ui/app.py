"""NiceGUI-интерфейс: три вкладки поверх тех же сценариев."""
from __future__ import annotations

from nicegui import ui

from ...application.bus import CommandBus, QueryBus
from ...application.commands import DeleteCollection, StartCollection, UpdateTelegramSettings
from ...application.queries import (
    CollectionAnalysisQuery,
    CollectionLinksQuery,
    ListCollections,
    TelegramSettingsQuery,
)
from ...domain.vacancies.collection import Region
from ...domain.vacancies.filters import AnalysisFilters

COUNTRIES = {"RU": "Россия", "RS": "Сербия", "TR": "Турция", "EU": "Европа", "AM": "Америка"}
SOURCE_COUNTRIES = {**COUNTRIES, "GLOBAL": "Мир"}
CITIES = {"1": "Москва", "2": "Санкт-Петербург", "3": "Екатеринбург", "4": "Новосибирск",
          "88": "Казань", "66": "Нижний Новгород", "53": "Краснодар", "76": "Ростов-на-Дону"}


def money(value) -> str:  # noqa: ANN001
    return "—" if value is None else f"{round(value):,}".replace(",", " ") + " ₽"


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


def register_ui(app, container) -> None:  # noqa: ANN001
    def queries() -> QueryBus:
        return container.get(QueryBus)

    def commands() -> CommandBus:
        return container.get(CommandBus)

    def collections_options() -> dict[int, str]:
        return {c.id: c.title for c in queries().dispatch(ListCollections())}

    @ui.page("/")
    def index_page() -> None:
        with ui.header().classes("items-center justify-between"):
            ui.label("job-analytics").classes("text-xl font-semibold")
            ui.label("сбор вакансий и аналитика рынка").classes("text-sm opacity-70")

        with ui.tabs().classes("w-full") as tabs:
            tab_collect = ui.tab("Сбор")
            tab_analysis = ui.tab("Анализ")
            tab_links = ui.tab("Ссылки")

        with ui.tab_panels(tabs, value=tab_collect).classes("w-full"):
            with ui.tab_panel(tab_collect):
                _collect_panel(container, queries, commands)
            with ui.tab_panel(tab_analysis):
                _analysis_panel(queries, collections_options)
            with ui.tab_panel(tab_links):
                _links_panel(queries, collections_options)


def _collect_panel(container, queries, commands) -> None:  # noqa: ANN001
    catalog = container.get(list[dict])

    @ui.refreshable
    def collection_list() -> None:
        items = queries().dispatch(ListCollections())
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
                            .props("flat dense color=negative")
                if item.progress:
                    ui.label(item.progress).classes("text-xs opacity-60")

    def _remove(collection_id: int) -> None:
        commands().dispatch(DeleteCollection(collection_id))
        collection_list.refresh()

    with ui.card().classes("w-full max-w-3xl"):
        query = ui.input("Текстовый запрос").classes("w-full")
        with ui.row().classes("items-end gap-4"):
            salary = ui.number("Зарплата от, ₽", min=0, step=10000).classes("w-48")
            only_salary = ui.switch("Только с зарплатой")
        regions = ui.select(region_options(), multiple=True, label="Откуда собирать") \
            .props("use-chips outlined").classes("w-full")
        sources = ui.select(
            {s["key"]: f"{s['name']} · {SOURCE_COUNTRIES.get(s['country'], s['country'])}"
             for s in catalog}, multiple=True,
                            label="Площадки", value=[s["key"] for s in catalog]) \
            .props("use-chips outlined").classes("w-full")

        settings = queries().dispatch(TelegramSettingsQuery())
        channels = ui.input("Свои Telegram-каналы (через запятую)",
                            value=", ".join(settings["channels"])).classes("w-full")
        template = ui.textarea(
            "Шаблон разбора поста (JSON: title/company/salary/region)",
            value=settings["template"]).classes("w-full")

        def save_settings() -> None:
            commands().dispatch(UpdateTelegramSettings(
                channels=tuple(c.strip() for c in (channels.value or "").split(",") if c.strip()),
                template=template.value or "",
            ))
            ui.notify("Настройки Telegram сохранены", type="positive")

        ui.button("Сохранить настройки Telegram", on_click=save_settings).props("flat")

        def start() -> None:
            if not query.value:
                ui.notify("Нужен текстовый запрос", type="warning")
                return
            commands().dispatch(StartCollection(
                query=query.value.strip(),
                sources=tuple(sources.value or ()),
                regions=parse_regions(list(regions.value or [])),
                salary_from=int(salary.value) if salary.value else None,
                exclude_no_salary=only_salary.value,
            ))
            ui.notify("Сбор запущен", type="positive")
            collection_list.refresh()

        ui.button("Начать", on_click=start).props("color=primary")

    ui.timer(2.0, collection_list.refresh)
    collection_list()


def _split(value: str) -> tuple[str, ...]:  # noqa: ANN001
    return tuple(part.strip() for part in (value or "").split(",") if part.strip())


def _analysis_panel(queries, collections_options) -> None:  # noqa: ANN001
    collection = ui.select(collections_options(), label="Сбор").classes("w-96")
    with ui.row().classes("items-end gap-4"):
        salary_from = ui.number("Зарплата от", min=0).classes("w-40")
        salary_to = ui.number("Зарплата до", min=0).classes("w-40")
        only_salary = ui.switch("Только с зарплатой")
    ui.label("берутся вакансии, чья вилка целиком попадает в диапазон") \
        .classes("text-xs opacity-60")
    with ui.row().classes("items-end gap-4"):
        skills_in = ui.input("Навыки: только с").classes("w-64")
        skills_out = ui.input("Навыки: исключить").classes("w-64")
    with ui.row().classes("items-end gap-4"):
        companies_in = ui.input("Компании: только").classes("w-64")
        companies_out = ui.input("Компании: исключить").classes("w-64")

    @ui.refreshable
    def result() -> None:
        if not collection.value:
            ui.label("Выбери сбор.").classes("opacity-60")
            return
        filters = AnalysisFilters(
            salary_from=int(salary_from.value) if salary_from.value else None,
            salary_to=int(salary_to.value) if salary_to.value else None,
            only_with_salary=only_salary.value,
            skills=_split(skills_in.value),
            excluded_skills=_split(skills_out.value),
            companies=_split(companies_in.value),
            excluded_companies=_split(companies_out.value),
        )
        view = queries().dispatch(CollectionAnalysisQuery(collection.value, filters))
        if view is None:
            ui.label("Сбор не найден").classes("text-negative")
            return
        with ui.row().classes("gap-4"):
            for label, value in (("минимум", view.salary["min"]), ("медиана", view.salary["median"]),
                                 ("средняя", view.salary["mean"]), ("максимум", view.salary["max"])):
                with ui.card().classes("min-w-40"):
                    ui.label(label).classes("text-xs uppercase opacity-60")
                    ui.label(money(value)).classes("text-xl font-semibold")
        ui.label(f"в анализе {view.count} · с зарплатой {view.with_salary}"
                 + (f" · склеено дублей {view.duplicates}" if view.duplicates else "")) \
            .classes("text-xs opacity-60")
        coverage = (f"навыки: {view.with_skills} из {view.count} — остальные догружаются в фоне"
                    if view.with_skills < view.count else "навыки: все вакансии разобраны")
        if view.relevance is not None:
            coverage += f" · текст совпадает с запросом: {round(view.relevance * 100)}%"
        ui.label(coverage).classes("text-xs opacity-60")

        with ui.row().classes("w-full gap-4 items-start"):
            with ui.card().classes("flex-1"):
                ui.label("Навыки").classes("font-semibold")
                top = max((s["count"] for s in view.skills), default=1)
                for item in view.skills[:15]:
                    with ui.row().classes("items-center gap-2 w-full no-wrap"):
                        ui.label(item["name"]).classes("w-48")
                        ui.linear_progress(value=item["count"] / top, show_value=False).classes("flex-1")
                        ui.label(str(item["count"])).classes("w-12 text-right")
            with ui.card().classes("flex-1"):
                ui.label("Компании").classes("font-semibold")
                top = max((c["count"] for c in view.companies), default=1)
                for item in view.companies[:15]:
                    with ui.row().classes("items-center gap-2 w-full no-wrap"):
                        ui.label(item["name"]).classes("w-48 truncate")
                        ui.linear_progress(value=item["count"] / top, show_value=False).classes("flex-1")
                        ui.label(str(item["count"])).classes("w-12 text-right")

    for widget in (collection, salary_from, salary_to, only_salary,
                   skills_in, skills_out, companies_in, companies_out):
        widget.on_value_change(lambda _: result.refresh())
    result()


def _links_panel(queries, collections_options) -> None:  # noqa: ANN001
    collection = ui.select(collections_options(), label="Сбор").classes("w-96")
    with ui.row().classes("items-end gap-4"):
        only_salary = ui.switch("Только с зарплатой")
        skills_in = ui.input("Навыки").classes("w-56")
        companies_in = ui.input("Компании").classes("w-56")

    @ui.refreshable
    def table_view() -> None:
        if not collection.value:
            ui.label("Выбери сбор.").classes("opacity-60")
            return
        filters = AnalysisFilters(
            only_with_salary=only_salary.value,
            skills=_split(skills_in.value),
            companies=_split(companies_in.value),
        )
        rows = queries().dispatch(CollectionLinksQuery(collection.value, filters)) or []
        ui.label(f"{len(rows)} вакансий").classes("text-xs opacity-60")
        ui.table(
            columns=[{"name": "title", "label": "Вакансия", "field": "title", "align": "left"},
                     {"name": "date", "label": "Опубликована", "field": "date", "align": "left"},
                     {"name": "salary", "label": "Зарплата", "field": "salary", "align": "left"},
                     {"name": "url", "label": "Ссылка", "field": "url", "align": "left"}],
            rows=[{"title": v.title, "date": v.published_at or "—",
                   "salary": money(v.salary_min or v.salary_max), "url": v.url} for v in rows],
            pagination=25,
        ).classes("w-full").props("dense")

    for widget in (collection, only_salary, skills_in, companies_in):
        widget.on_value_change(lambda _: table_view.refresh())
    table_view()
