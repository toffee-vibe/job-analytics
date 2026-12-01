from job_analytics.infrastructure.scrapers.telegram import _grab, _normalize

POST = """Ищем Python-разработчика в Сбере
Компания: Сбер
Зарплата: 250 000 - 350 000 ₽
Город: Москва
Пишите: hr@sber.ru
"""


def test_normalize_channel():
    assert _normalize("@forpython") == "forpython"
    assert _normalize("https://t.me/s/forpython") == "forpython"
    assert _normalize("t.me/forpython/") == "forpython"
    assert _normalize(" forpython ") == "forpython"


def test_template_extracts_fields():
    template = {
        "title": r"Ищем (.+)",
        "company": r"Компания:\s*(.+)",
        "region": r"Город:\s*(.+)",
        "salary": r"Зарплата:\s*(.+)",
    }
    assert _grab(POST, template["title"]) == "Python-разработчика в Сбере"
    assert _grab(POST, template["company"]) == "Сбер"
    assert _grab(POST, template["region"]) == "Москва"
    assert _grab(POST, template["salary"]) == "250 000 - 350 000 ₽"


def test_bad_regex_does_not_crash():
    assert _grab(POST, "([") == ""
    assert _grab(POST, None, "по умолчанию") == "по умолчанию"
