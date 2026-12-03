"""Удаляет из сбора вакансии, которые не относятся к запросу.

Смотрим только ту часть, где есть описание: если текста нет, судить не о чем.
"""
import os
import sqlite3
import sys


def main(collection_id: int) -> None:
    connection = sqlite3.connect(os.environ.get("JOB_DB", "data/app.db"))
    query = connection.execute(
        "select query from collections where id=?", (collection_id,)).fetchone()
    if query is None:
        print("сбор", collection_id, "не найден")
        return
    words = [w.lower() for w in query[0].split() if len(w) > 2]
    rows = connection.execute(
        "select id, title, skills, description from vacancies "
        "where collection_id=? and description is not null and description != ''",
        (collection_id,)).fetchall()
    junk = []
    for row_id, title, skills, description in rows:
        blob = (title + " " + (skills or "") + " " + description).lower()
        if not any(word in blob for word in words):
            junk.append(row_id)
    connection.executemany("delete from vacancies where id=?", [(i,) for i in junk])
    connection.commit()
    print("сбор", collection_id, ": удалено", len(junk), "из", len(rows), "разобранных")


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        main(int(arg))
