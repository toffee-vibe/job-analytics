import pytest

from job_analytics.infrastructure.persistence.sqlalchemy.engine import make_engine
from job_analytics.infrastructure.persistence.sqlalchemy.repository import (
    SqlAlchemyCollectionRepository,
    SqlAlchemyVacancyRepository,
)


@pytest.fixture
def engine(tmp_path):
    return make_engine(str(tmp_path / "test.db"))


@pytest.fixture
def collections(engine):
    return SqlAlchemyCollectionRepository(engine)


@pytest.fixture
def vacancies(engine):
    return SqlAlchemyVacancyRepository(engine)
