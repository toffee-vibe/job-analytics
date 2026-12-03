from datetime import datetime, timedelta, timezone

from job_analytics.domain.vacancies.skill_lexicon import extract_skills
from job_analytics.infrastructure.scrapers.common import (
    detect_currency,
    finalize,
    is_fresh,
    parse_salary,
    parse_salary_intl,
)


def test_salary_detects_local_currencies():
    assert parse_salary("18 000 000 сум") == (18_000_000, None, "UZS")
    assert parse_salary("600 000 - 900 000 тенге") == (600_000, 900_000, "KZT")
    # местный формат с точками разбирает отдельная функция
    assert parse_salary_intl("45.000 ₺") == (45_000, None, "TRY")


def test_salary_rub_and_dollar():
    assert parse_salary("от 150 000 до 250 000 руб.") == (150_000, 250_000, "RUB")
    assert parse_salary("100 000 $") == (100_000, None, "USD")


def test_salary_hourly_is_not_monthly():
    lo, hi, currency = parse_salary("1 000 ₽ в час")
    assert (lo, hi) == (None, None)
    assert currency == "RUB"


def test_salary_limits_depend_on_currency():
    # 18 млн сум — нормальная зарплата, а для рублей это мусор
    assert parse_salary("18 000 000 сум")[0] == 18_000_000
    assert parse_salary("18 000 000 руб.")[0] is None


def test_detect_currency():
    assert detect_currency("зарплата в сумах") == "UZS"
    assert detect_currency("₸ 500 000") == "KZT"
    assert detect_currency("500 000") == "RUB"


def test_is_fresh():
    assert is_fresh(datetime.now(timezone.utc).isoformat())
    old = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat()
    assert not is_fresh(old)
    assert is_fresh(None)


def test_finalize_dedupes_and_filters():
    rows = [
        {"url": "https://a/1", "title": "Python", "salary_min": 100_000,
         "salary_max": 200_000, "currency": "RUB", "region": "Москва"},
        {"url": "https://a/1", "title": "Python", "salary_min": 100_000,
         "salary_max": 200_000, "currency": "RUB", "region": "Москва"},
        {"url": "https://a/2", "title": "Python без зарплаты", "salary_min": None,
         "salary_max": None, "currency": "RUB", "region": "Москва"},
    ]
    assert len(finalize(rows)) == 2
    # зарплатный порог здесь не применяется: числа ещё в разных валютах,
    # сравнение с рублями делает анализ после конвертации
    assert len(finalize(rows, salary_from=250_000)) == 2
    assert len(finalize(rows, exclude_no_salary=True)) == 1


def test_extract_skills_matches_whole_words():
    skills = extract_skills("Пишем на Python, немного JavaScript, местами Java")
    assert "Python" in skills and "Java" in skills and "JavaScript" in skills
    assert "Node.js" in extract_skills("Node.js и FastAPI")


def test_extract_skills_ignores_plain_text():
    assert extract_skills("Курьер, доставка еды, свободный график") == []


def test_extract_skills_limit_and_noise():
    text = "Python Django FastAPI PostgreSQL Docker Kubernetes Redis Kafka Airflow Spark"
    skills = extract_skills(text, limit=5)
    assert len(skills) == 5
    # «Go» не должен находиться внутри «Google»
    assert "Go" not in extract_skills("Google и алгоритмы")
