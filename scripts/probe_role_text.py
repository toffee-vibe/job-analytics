import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch
from job_analytics.infrastructure.scrapers.hhlike import total_from


def count(params):
    url = "https://hh.ru/search/vacancy?" + urllib.parse.urlencode(
        {"items_on_page": "20", **params})
    return total_from(fetch(url))


checks = [("96", "Программист"), ("58", "Курьер"), ("165", "Менеджер"),
          ("104", "Аналитик"), ("34", "Бухгалтер")]
for role, name in checks:
    with_text = count({"text": "python", "professional_role": role})
    without = count({"professional_role": role})
    print(f"{name}: с текстом {with_text}, без текста {without}, "
          f"{'ТЕКСТ ИГНОРИРУЕТСЯ' if with_text == without else 'ок'}")
