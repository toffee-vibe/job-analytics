# job-analytics

Собирает вакансии с job-бордов и показывает рынок: зарплаты, навыки, компании.
Python без внешних зависимостей — SQLite и стандартная библиотека.

![Сбор](docs/screen-collect.png)
![Анализ](docs/screen-analysis.png)

## Что умеет

- **Сбор.** Запрос, регионы и страны, «зарплата от», «только с зарплатой»,
  выбор площадок. Сбор идёт в фоне, прогресс виден, упавшая площадка не ломает
  остальные. Сбор удаляется вместе с вакансиями.
- **Анализ.** Минимум, максимум, среднее, медиана, p10/p25/p75/p90, топ навыков
  и компаний. Одна и та же вакансия с разных площадок склеивается (совпадение
  компании, названия и города), навыки дублей объединяются — во «Ссылках» при
  этом остаются все адреса. Фильтры (зарплата, навыки, компании, поиск) влияют только на
  расчёт — данные не меняются. Навыки и компании ищутся по подстроке и
  исключаются так же: «Сбер» ловит и «Сбер. IT», и «Тех-сбер».
- **Ссылки.** Вакансия, дата публикации, зарплата, почта, фильтры те же.
- Дата публикации берётся из выдачи или API, у hh.ru и zarplata.ru — со страницы
  вакансии (первым N карточкам). Вакансии старше 120 дней отбрасываются там, где
  дата известна; площадки без даты (habr, superjob, infostud, isbul, himalayas,
  bsj) по возрасту не режутся — это видно по пустой колонке «Опубликована».

## Быстрый старт

```bash
pip install -e .
job-analytics            # http://127.0.0.1:8099
```

Без установки:

```bash
PYTHONPATH=src python -m job_analytics
make run
```

База — `data/app.db` (SQLite), путь меняется переменной `JOB_DB`, порт — `PORT`.

## Архитектура

DDD + Clean Architecture + CQRS: домен не знает про HTTP, SQL и парсеры;
зависимости идут внутрь.

```
src/job_analytics/
├── domain/                  # правила предметной области
│   ├── shared/money.py      # Money, Currency, Period
│   └── vacancies/
│       ├── vacancy.py       # Vacancy, Skills, Company
│       ├── collection.py    # Collection — агрегат со статусами
│       ├── filters.py       # AnalysisFilters — что попадает в расчёт
│       └── analysis.py      # Analysis, SalarySummary
├── application/             # сценарии (use cases)
│   ├── ports.py             # репозитории, источники, раннер
│   ├── commands.py          # StartCollection, DeleteCollection
│   ├── queries.py           # ListCollections, Analysis, Links
│   ├── collect.py           # сценарий сбора
│   ├── bus.py               # CommandBus и QueryBus
│   └── dto.py               # модели для веба
├── infrastructure/
│   ├── persistence/sqlite/  # схема и репозитории
│   └── scrapers/            # 16 адаптеров площадок
├── presentation/web/        # HTTP-слой и статика
└── container.py             # сборка зависимостей
```

Подробнее — [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**CQRS.** Чтение и запись разведены: `StartCollection` создаёт агрегат и
запускает сценарий сбора, а `CollectionAnalysisQuery` собирает DTO только из
доменных объектов. Команды ничего не возвращают, кроме идентификатора.

**Rich domain model.** `Money` сам знает про период и приводит почасовку к
месяцу, `Vacancy` — про свежесть и навыки, `Collection` — про допустимые
переходы статусов, `AnalysisFilters` — что попадает в расчёт. Сервисный слой
их только вызывает.

## Площадки

| Ключ | Сайт | Страна |
|---|---|---|
| hh | hh.ru | Россия |
| zarplata | zarplata.ru | Россия |
| habr | career.habr.com | Россия |
| superjob | superjob.ru | Россия |
| rabota | rabota.ru | Россия |
| telegram | публичные превью каналов | Россия |
| infostud | poslovi.infostud.com | Европа |
| isbul | isbul.net | Турция |
| remoteok | remoteok.com | Америка |
| remotive | remotive.com | Америка |
| himalayas | himalayas.app | Америка |
| nomads | workingnomads.co | Америка |
| wwr | weworkremotely.com | Америка |
| jobicy | jobicy.com | Америка |
| arbeitnow | arbeitnow.com | Европа |
| bsj | berlinstartupjobs.com | Европа |

Новая площадка — модуль в `infrastructure/scrapers` с функцией `search()` и
строка в `registry.py`.

## Тесты

55 тестов: домен, фильтры, репозитории, сценарий сбора (включая «одна площадка
упала — остальные доработали») и разбор HTTP-фильтров.

```bash
make test
# или
PYTHONPATH=src python -m unittest discover -s tests -v
```

## Ограничения

- hh отдаёт 2 000 вакансий на запрос (100 страниц по 20), поэтому запрос
  дробится по регионам и странам, а при упоре в потолок — ещё и по профессиям.
- hh.ru не публикует почты, LinkedIn и Indeed закрыты для анонимных запросов.
- Навыки разбираются со страницы вакансии; там, где такого блока нет, их
  догружает `scripts/enrich.py` (повторный проход по ссылкам).
- Регион внутри страны режет только hh.ru — остальные площадки не отдают город
  в выдаче.

## Лицензия

MIT.
