import sqlite3

from job_analytics.infrastructure.persistence.sqlalchemy.engine import make_engine
from job_analytics.infrastructure.persistence.sqlalchemy.repository import SqlAlchemyVacancyRepository
from job_analytics.domain.vacancies.vacancy import Vacancy


OLD_SCHEMA = """
CREATE TABLE collections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, query TEXT NOT NULL, salary_from INTEGER,
    exclude_no_salary INTEGER DEFAULT 0, sources TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new', progress TEXT, error TEXT,
    created_at TEXT NOT NULL, finished_at TEXT
);
CREATE TABLE vacancies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    collection_id INTEGER NOT NULL, source TEXT NOT NULL, url TEXT NOT NULL,
    title TEXT NOT NULL, company TEXT, salary_min INTEGER, salary_max INTEGER,
    currency TEXT, email TEXT, description TEXT, skills TEXT, region TEXT,
    published_at TEXT,
    UNIQUE(collection_id, url)
);
"""


def test_old_database_is_migrated(tmp_path):
    path = tmp_path / "old.db"
    connection = sqlite3.connect(path)
    connection.executescript(OLD_SCHEMA)
    connection.commit()
    connection.close()

    engine = make_engine(str(path))
    with engine.connect() as conn:
        vacancy_columns = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(vacancies)")}
        collection_columns = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(collections)")}
    assert {"period", "details_at", "title_at", "details_attempts"} <= vacancy_columns
    assert "region" in collection_columns

    repository = SqlAlchemyVacancyRepository(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "INSERT INTO collections (title, query, sources, created_at) VALUES ('t','q','[]','2026-01-01')")
    assert repository.save_many(1, [Vacancy(source="hh.ru", url="https://hh/1",
                                            title="Python")]) == 1
    engine.dispose()
