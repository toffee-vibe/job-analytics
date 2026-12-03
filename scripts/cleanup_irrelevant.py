"""Удаляет из сбора вакансии, которые не относятся к запросу.

Осторожно: при пустом/коротком запросе ничего не удаляет — иначе можно
стереть весь сбор. Есть --dry-run.
"""
import os
import sqlite3
import sys

from job_analytics.application.queries import search_terms


def main(collection_id: int, dry_run: bool = False) -> None:
    connection = sqlite3.connect(os.environ.get("JOB_DB", "data/app.db"))
    row = connection.execute("select query from collections where id=?", (collection_id,)).fetchone()
    if row is None:
        print("сбор", collection_id, "не найден")
        return
    words = search_terms(row[0])
    if not words:
        print("сбор", collection_id, ": пустой или слишком короткий запрос — чистить нечего")
        return
    rows = connection.execute(
        "select id, title, skills, description from vacancies "
        "where collection_id=? and description is not null and description != ''",
        (collection_id,)).fetchall()
    junk = []
    for row_id, title, skills, description in rows:
        blob = (title + " " + (skills or "") + " " + description).lower()
        if not any(word.casefold() in blob for word in words):
            junk.append(row_id)
    if dry_run:
        print("сбор", collection_id, ": было бы удалено", len(junk), "из", len(rows))
        return
    connection.executemany("delete from vacancies where id=?", [(i,) for i in junk])
    connection.commit()
    print("сбор", collection_id, ": удалено", len(junk), "из", len(rows), "разобранных")


if __name__ == "__main__":
    args = [arg for arg in sys.argv[1:] if not arg.startswith("-")]
    dry = "--dry-run" in sys.argv
    for arg in args:
        main(int(arg), dry_run=dry)
