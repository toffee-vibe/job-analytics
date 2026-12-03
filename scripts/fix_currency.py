"""Проставляет валюту старым записям, где её не распознали (OTHER).

Вакансии уже в базе, а курса для OTHER нет — определяем по региону.
"""
import os
import sqlite3

REGION_CURRENCY = (
    ("Ташкент", "UZS"), ("Самарканд", "UZS"), ("Навои", "UZS"), ("Бухара", "UZS"),
    ("Андижан", "UZS"), ("Фергана", "UZS"), ("Нукус", "UZS"), ("Узбекистан", "UZS"),
    ("Зангиатинский", "UZS"), ("Чирчик", "UZS"), ("Янгиюль", "UZS"), ("Алмалык", "UZS"),
    ("Бекабад", "UZS"), ("Хорезм", "UZS"), ("Каракалпак", "UZS"), ("Термез", "UZS"),
    ("Наманган", "UZS"), ("Джизак", "UZS"), ("Сырдарь", "UZS"), ("Сурхандарь", "UZS"),
    ("Алматы", "KZT"), ("Астана", "KZT"), ("Шымкент", "KZT"), ("Казахстан", "KZT"),
    ("Минск", "BYN"), ("Беларусь", "BYN"),
    ("Тбилиси", "GEL"), ("Батуми", "GEL"),
    ("Ереван", "AMD"), ("Баку", "AZN"), ("Бишкек", "KGS"),
    ("Киев", "UAH"), ("Украина", "UAH"),
    ("Белград", "RSD"), ("Нови-Сад", "RSD"), ("Сербия", "RSD"),
    ("Стамбул", "TRY"), ("Анкара", "TRY"), ("Измир", "TRY"), ("Турция", "TRY"),
)


def main() -> None:
    connection = sqlite3.connect(os.environ.get("JOB_DB", "data/app.db"))
    updated = 0
    for needle, code in REGION_CURRENCY:
        cursor = connection.execute(
            "update vacancies set currency=? where currency='OTHER' and region like ?",
            (code, f"%{needle}%"))
        updated += cursor.rowcount
    connection.commit()
    left = connection.execute(
        "select count(*) from vacancies where currency='OTHER'").fetchone()[0]
    print("проставлено:", updated, "| осталось OTHER:", left)


if __name__ == "__main__":
    main()
