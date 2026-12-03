from datetime import datetime, timedelta, timezone

import pytest

from job_analytics.domain.errors import DomainError
from job_analytics.domain.shared.money import Currency, Money, Period
from job_analytics.domain.vacancies.analysis import Analysis, SalarySummary
from job_analytics.domain.vacancies.collection import (
    Collection, CollectionStatus, InvalidTransition, Region,
)
from job_analytics.domain.vacancies.filters import AnalysisFilters
from job_analytics.domain.vacancies.vacancy import Company, Skills, Vacancy


# ---------- деньги ----------
def test_midpoint_and_empty():
    assert Money(100_000, 200_000).midpoint == 150_000
    assert Money(min=100_000).midpoint == 100_000
    assert Money.none().midpoint is None


def test_range_is_swapped():
    money = Money(300_000, 100_000)
    assert (money.min, money.max) == (100_000, 300_000)


def test_hourly_is_converted_to_month():
    money = Money(1_000, 2_000, Currency.RUB, Period.HOUR)
    assert not money.is_monthly
    assert (money.monthly.min, money.monthly.max) == (160_000, 320_000)


def test_daily_and_yearly():
    assert Money(5_000, None, Currency.RUB, Period.DAY).monthly.min == 5_000 * 21
    assert Money(1_200_000, None, Currency.RUB, Period.YEAR).monthly.min == 100_000


def test_unknown_period_is_not_converted():
    money = Money(1_000, 2_000, Currency.RUB, Period.UNKNOWN)
    assert money.monthly == money
    assert money.is_monthly


def test_zero_boundary_survives():
    money = Money(0, 1_000, Currency.RUB, Period.HOUR).monthly
    assert money.min == 0 and money.max == 160_000


def test_junk_bounds_are_dropped():
    assert Money("100000", 5).min is None
    assert Money(-5_000, 1_000).min is None


def test_fits_is_inside_range():
    money = Money(100_000, 200_000)
    assert money.fits(None, None)
    assert money.fits(100_000, 200_000)
    assert money.fits(50_000, 250_000)
    assert not money.fits(150_000, None)  # нижняя граница ниже запрошенной
    assert not money.fits(None, 150_000)  # верхняя выше потолка
    assert not money.fits(250_000, None)
    assert not Money.none().fits(100_000, None)


def test_fits_single_bound_uses_known_edge():
    only_min = Money(100_000, None)
    assert only_min.fits(90_000, None)
    assert not only_min.fits(None, 90_000)
    assert not only_min.fits(110_000, None)


def test_currency_parse():
    assert Currency.parse("rub") is Currency.RUB
    assert Currency.parse("") is Currency.RUB
    assert Currency.parse("UZS") is Currency.UZS
    assert Currency.parse("XYZ") is Currency.OTHER
    assert Period.parse("hourly") is Period.UNKNOWN


# ---------- вакансия ----------
RAW = {
    "source": "hh.ru", "url": "https://hh.ru/vacancy/1",
    "title": "Python-разработчик", "company": "  Сбер.  IT ",
    "salary_min": 100_000, "salary_max": 200_000, "currency": "RUB",
    "skills": ["Python", "SQL", "py"], "published_at": "2026-11-01T10:00:00",
}


def test_from_raw():
    vacancy = Vacancy.from_raw(RAW)
    assert vacancy.company.name == "Сбер. IT"
    assert "Python" in vacancy.skills.as_list()
    assert vacancy.has_skill("python")
    assert not vacancy.has_skill("pyth")  # целиком, не подстрокой
    assert vacancy.has_company("сбер")  # компании — подстрокой


def test_from_raw_rejects_garbage():
    assert Vacancy.from_raw({"source": "x"}) is None
    assert Vacancy.from_raw({**RAW, "title": "  "}) is None


def test_unknown_period_does_not_kill_vacancy():
    vacancy = Vacancy.from_raw({**RAW, "period": "hourly"})
    assert vacancy is not None
    assert vacancy.salary.period is Period.UNKNOWN


def test_string_salary_becomes_empty():
    vacancy = Vacancy.from_raw({**RAW, "salary_min": "100 000", "salary_max": None})
    assert vacancy is not None and vacancy.salary.min is None


def test_timezone_is_kept():
    offset = Vacancy.from_raw({**RAW, "published_at": "2026-11-01T23:30:00+03:00"})
    assert offset.published_at.utcoffset() == timedelta(hours=3)
    zulu = Vacancy.from_raw({**RAW, "published_at": "2026-11-01T23:30:00Z"})
    assert zulu.published_at.utcoffset() == timedelta(0)


def test_freshness():
    vacancy = Vacancy.from_raw(RAW)
    now = datetime(2026, 11, 15, tzinfo=timezone.utc)
    assert vacancy.is_fresh(now, timedelta(days=120))
    assert not vacancy.is_fresh(now, timedelta(days=1))


def test_skills_are_clean():
    skills = Skills.parse(["Python", "python", "C", "R", None, "  ", "x" * 61])
    assert skills.as_list() == ["Python", "C", "R"]


# ---------- анализ ----------
def make(amount, currency=Currency.RUB, company="Acme", skills=("Python",), period=Period.MONTH):
    return Vacancy(source="tests", url=f"https://x/{amount}/{company}/{skills}/{period}",
                   title=f"вакансия {amount} {period.value} {','.join(skills)}",
                   company=Company(company),
                   salary=Money(amount, None, currency, period),
                   skills=Skills.parse(list(skills)))


def test_quantiles():
    summary = SalarySummary.from_values([100, 200, 300, 400, 500])
    assert (summary.minimum, summary.median, summary.maximum) == (100, 300, 500)
    assert summary.p25 == 200 and summary.p75 == 400


def test_rounding_is_not_bankers():
    assert SalarySummary.from_values([1, 2]).median == 2
    assert SalarySummary.from_values([2, 3]).median == 3


def test_analysis_skips_foreign_and_tiny():
    analysis = Analysis.build([make(100_000), make(200_000),
                               make(500_000, currency=Currency.USD), make(1_000)])
    assert analysis.salary.count == 2
    assert analysis.salary.median == 150_000


def test_hourly_reaches_statistics():
    analysis = Analysis.build([make(2_000, period=Period.HOUR), make(100_000)])
    assert analysis.salary.count == 2
    assert analysis.salary.maximum == 320_000


def test_duplicates_merged_with_skills_union():
    first = Vacancy(source="hh.ru", url="https://hh/1", title="Python-разработчик",
                    company=Company("Сбер"), salary=Money(100_000, 200_000),
                    skills=Skills.parse(["Python", "SQL"]))
    second = Vacancy(source="zarplata.ru", url="https://zp/9", title=" python-разработчик ",
                     company=Company("сбер"), skills=Skills.parse(["Python", "Docker"]))
    analysis = Analysis.build([first, second])
    assert len(analysis.vacancies) == 1 and analysis.duplicates == 1
    assert {s.name for s in analysis.vacancies[0].skills} == {"Python", "SQL", "Docker"}
    assert analysis.vacancies[0].salary.min == 100_000


def test_dedupe_can_be_disabled():
    rows = [Vacancy(source="a", url="https://a/1", title="t", company=Company("c")),
            Vacancy(source="b", url="https://b/1", title="t", company=Company("c"))]
    assert len(Analysis.build(rows, dedupe=False).vacancies) == 2


# ---------- фильтры ----------
SBER = Vacancy(source="t", url="https://x/1", title="Python", company=Company("Сбер. IT"),
               salary=Money(100_000, 200_000), skills=Skills.parse(["Python", "C++"]))
TECH = Vacancy(source="t", url="https://x/2", title="Python", company=Company("Тех-сбер"),
               salary=Money(300_000, 400_000), skills=Skills.parse(["JavaScript"]))


def test_filters_company_substring_and_skills():
    assert AnalysisFilters(companies=("Сбер",)).matches(SBER)
    assert AnalysisFilters(companies=("Сбер",)).matches(TECH)
    assert AnalysisFilters(skills=("C++",)).matches(SBER)
    assert not AnalysisFilters(skills=("Java",)).matches(TECH)
    assert AnalysisFilters(skills=("JavaScript",)).matches(TECH)


def test_filters_require_all_selected_skills():
    both = Vacancy(source="t", url="https://x/9", title="Python", company=Company("Acme"),
                   skills=Skills.parse(["Python", "Django"]))
    assert AnalysisFilters(skills=("Python", "Django")).matches(both)
    assert not AnalysisFilters(skills=("Python", "Kafka")).matches(both)


def test_filters_ignore_empty_strings():
    assert AnalysisFilters(companies=("", " ")).matches(SBER)
    assert AnalysisFilters(excluded_skills=("",)).matches(SBER)


def test_inverted_bounds_raise():
    with pytest.raises(DomainError):
        AnalysisFilters(salary_from=300_000, salary_to=100_000)


def test_unknown_currency_never_passes_salary_filters():
    money = Money(18_000_000, 20_000_000, Currency.OTHER)
    assert not money.fits(1_000_000, None)
    assert not money.fits(None, 1_000_000)
    assert money.fits(None, None)


def test_converted_money_passes_filters():
    money = Money(18_000_000, 20_000_000, Currency.UZS).in_rub(0.0069)
    assert money.currency is Currency.RUB
    assert money.fits(100_000, None)
    assert not money.fits(1_000_000, None)


def test_only_with_salary():
    empty = Vacancy(source="t", url="https://x/3", title="t")
    assert not AnalysisFilters(only_with_salary=True).matches(empty)


# ---------- агрегат ----------
def test_collection_lifecycle():
    collection = Collection(query="python", sources=("hh",))
    collection.start()
    collection.report("hh.ru: поиск")
    collection.finish()
    assert collection.status is CollectionStatus.DONE


def test_collection_guards():
    collection = Collection(query="python", sources=("hh",))
    with pytest.raises(InvalidTransition):
        collection.finish()
    collection.start()
    with pytest.raises(InvalidTransition):
        collection.start()
    collection.fail("сеть легла")
    assert collection.error == "сеть легла"
    with pytest.raises(InvalidTransition):
        collection.fail("ещё раз")


def test_collection_retry_and_error_kept():
    collection = Collection(query="python", sources=("hh",))
    collection.start()
    collection.fail("boom")
    collection.start()
    assert collection.status is CollectionStatus.RUNNING and collection.error is None

    other = Collection(query="python", sources=("hh",))
    other.start()
    other.finish(error="часть площадок упала")
    assert other.error == "часть площадок упала"


def test_regions():
    collection = Collection(query="python", sources=("hh",),
                            regions=(Region("RU", "Москва", "1"), Region("RU", "Россия")))
    assert collection.areas == ["1"]
    assert collection.countries == {"RU"}
    assert collection.title == "python · Москва, Россия"


def test_fits_uses_monthly_values():
    yearly = Money(1_200_000, None, Currency.RUB, Period.YEAR)
    assert yearly.monthly.min == 100_000
    assert yearly.fits(90_000, 110_000)
    assert not yearly.fits(150_000, None)
    hourly = Money(1_000, None, Currency.RUB, Period.HOUR)
    assert hourly.fits(150_000, 200_000)


def test_query_filter_matches_whole_words():
    vacancy = Vacancy(source="t", url="https://x/10", title="Frontend",
                      company=Company("Acme"), skills=Skills.parse(["JavaScript"]))
    assert AnalysisFilters(query="javascript").matches(vacancy)
    assert not AnalysisFilters(query="java").matches(vacancy)


def test_different_vacancies_are_not_merged():
    first = Vacancy(source="hh", url="https://hh/1", title="DevOps Engineer",
                    company=Company("Alabuga"), salary=Money(157_500, None))
    second = Vacancy(source="hh", url="https://hh/2", title="DevOps Engineer",
                     company=Company("Alabuga"), salary=Money(375_000, None))
    analysis = Analysis.build([first, second])
    assert len(analysis.vacancies) == 1
    # зарплата выбирается детерминированно, независимо от порядка
    assert Analysis.build([second, first]).salary.median == analysis.salary.median
    assert analysis.salary.median == 375_000


def test_posts_without_company_are_not_merged():
    first = Vacancy(source="li", url="https://li/1", title="пост LinkedIn")
    second = Vacancy(source="li", url="https://li/2", title="пост LinkedIn")
    assert len(Analysis.build([first, second]).vacancies) == 2


def test_skills_are_canonicalized():
    skills = Skills.parse(["python", "PYTHON", "clickhouse", "ClickHouse", "pandas"])
    assert skills.as_list() == ["Python", "ClickHouse", "Pandas"]


def test_from_raw_survives_bad_types():
    vacancy = Vacancy.from_raw({"source": "x", "url": "u", "title": 123,
                                "skills": "Python, SQL"})
    assert vacancy is not None
    assert vacancy.title == "123"
    assert vacancy.skills.as_list() == ["Python", "SQL"]



def test_quantiles_include_p10_p90_mean():
    summary = SalarySummary.from_values([100, 200, 300, 400, 500])
    assert summary.p10 == 140   # линейная интерполяция
    assert summary.p90 == 460
    assert summary.mean == 300


def test_currency_conversion_reaches_statistics(collections, vacancies, rates):
    from job_analytics.application.queries import (
        CollectionAnalysisHandler, CollectionAnalysisQuery,
    )
    from job_analytics.domain.shared.money import Currency

    collection = collections.add(Collection(query="python", sources=("hh",)))
    vacancies.save_many(collection.id, [
        Vacancy(source="hh.ru", url="https://hh/1", title="Python",
                salary=Money(18_000_000, 20_000_000, Currency.UZS)),
        Vacancy(source="hh.ru", url="https://hh/2", title="Python",
                salary=Money(150_000, 200_000)),
    ])
    view = CollectionAnalysisHandler(collections, vacancies, rates)(
        CollectionAnalysisQuery(collection.id, AnalysisFilters()))
    # узбекская вилка ~133 тыс. рублей (середина), рублёвая 150-200 тыс.
    assert view.salary["min"] == 133_000
    assert view.salary["max"] == 175_000


def test_links_filter_applies_before_pagination(collections, vacancies, rates):
    from job_analytics.application.queries import SearchLinksHandler, SearchLinksQuery

    collection = collections.add(Collection(query="python", sources=("hh",)))
    vacancies.save_many(collection.id, [
        Vacancy(source="hh.ru", url=f"https://hh/{i}", title=f"Python {i}",
                company=Company("Acme" if i < 4 else "Rare"))
        for i in range(5)
    ])
    handler = SearchLinksHandler(vacancies, rates)
    only_rare = handler(SearchLinksQuery(text="python", limit=1,
                                         filters=AnalysisFilters(companies=("Rare",))))
    assert len(only_rare) == 1 and only_rare[0].company == "Rare"

