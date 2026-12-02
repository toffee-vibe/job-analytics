# job-analytics

Собирает вакансии с job-бордов и показывает рынок: зарплаты, навыки, компании.

[![ci](https://github.com/toffee-vibe/job-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/toffee-vibe/job-analytics/actions/workflows/ci.yml)

![Интерфейс](docs/screen-ui.png)

## Стек

- **FastAPI** — REST API, **NiceGUI** — интерфейс (три вкладки, один процесс).
- **SQLAlchemy Core** как query builder, **SQLite** как хранилище.
- **dishka** — DI-контейнер, **structlog** — структурные логи.
- **httpx** — HTTP-транспорт парсеров, **selectolax** — разбор HTML.
- **pytest** — тесты, **hatchling** — сборка пакета.

## Быстрый старт

```bash
uv sync --extra dev
uv run job-analytics          # http://127.0.0.1:8099
```

Без установки: `PYTHONPATH=src python -m job_analytics`.

Переменные окружения: `JOB_DB` (путь к базе, по умолчанию `data/app.db`),
`PORT`, `HOST`, `LOG_LEVEL`.

## Что умеет

- **Сбор.** Запрос, страны и города, «зарплата от», «только с зарплатой», выбор
  площадок. Сбор идёт в фоне, прогресс виден, упавшая площадка не ломает
  остальные, сбор удаляется вместе с вакансиями. Сбор, оборванный перезапуском
  сервера, помечается failed, а не висит вечно в running.
- **Свои Telegram-каналы.** На вкладке «Сбор» можно вписать любые каналы
  (`forpython`, `@my_channel`, `https://t.me/s/my_channel`) и свой шаблон
  разбора поста — JSON с регулярками:
  `{"title": "^(.+)", "company": "Компания:\\s*(.+)", "salary": "Зарплата:\\s*(.+)"}`.
  Без шаблона заголовком становится первая строка поста.
- **Анализ.** Минимум, максимум, среднее, медиана, p10/p25/p75/p90, навыки и
  компании. Дубли одной вакансии с разных площадок склеиваются (компания +
  название + город), навыки объединяются; во «Ссылках» дубли остаются.
- **Ссылки.** Вакансия, дата, зарплата, почта, фильтры.

## Архитектура

DDD + Clean Architecture + CQRS: домен не знает про HTTP, SQL и парсеры.

```
src/job_analytics/
├── domain/                  # Money, Vacancy, Collection, AnalysisFilters, Analysis
├── application/             # порты, команды, запросы, шины, сценарий сбора
├── infrastructure/
│   ├── persistence/sqlalchemy/   # модели и репозитории
│   ├── scrapers/                 # 16 адаптеров площадок
│   ├── di.py                     # провайдеры dishka
│   ├── runner.py                 # фоновые потоки
│   └── logging_setup.py          # structlog
└── presentation/
    ├── api/                      # FastAPI-роуты
    └── ui/                       # NiceGUI-страницы
```

**CQRS.** `CommandBus` и `QueryBus` — разные типы: команды меняют состояние и
возвращают идентификатор, запросы только читают.

**DI.** Всё собирается в `infrastructure/di.py`; FastAPI получает зависимости
через `FromDishka`, NiceGUI — из синхронного контейнера.

Подробнее — [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Площадки

hh.ru, zarplata.ru, career.habr.com, superjob.ru, rabota.ru, Telegram-каналы,
**linkedin.com** (вакансии и посты), poslovi.infostud.com (Сербия), isbul.net
(Турция), remoteok.com, remotive.com, himalayas.app, workingnomads.co,
weworkremotely.com, jobicy.com, arbeitnow.com, berlinstartupjobs.com.

Новая площадка — модуль в `infrastructure/scrapers` с функцией `search()` и
строка в `registry.py`.

## Тесты

```bash
uv run pytest -q        # 56 тестов
```

## Ограничения

- hh.ru отдаёт до 2000 вакансий на запрос (100 страниц по 20). Если вакансий
  больше, запрос режется по профессиям, а слишком плотная профессия — ещё и по
  датам публикации: текст и фильтры остаются те же, куски не пересекаются.
  Так по запросу «python» собирается ~7 тысяч вместо упора в 2000.
- В маленьких регионах hh игнорирует текстовый запрос и отдаёт «похожие»
  вакансии, поэтому региональный обход включается только для городов,
  выбранных пользователем.
- Почты hh.ru не публикует, LinkedIn и Indeed закрыты для анонимных запросов.
- Дата публикации известна не для всех площадок; без даты вакансия не отсекается
  по возрасту.
- LinkedIn: вакансии берутся из гостевого поиска (без авторизации, отдаёт 25
  карточек на страницу и быстро упирается в 429). Постов у LinkedIn нет в
  публичном поиске: адаптер читает ссылки из \`LINKEDIN_POSTS\` (через запятую)
  или ищет их через DuckDuckGo — если тот отдал капчу, источник честно пишет об
  этом в прогрессе и не выдумывает вакансии.

## Лицензия

MIT.
