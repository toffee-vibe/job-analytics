import pytest

from job_analytics.infrastructure.persistence.sqlalchemy.engine import make_engine
from job_analytics.infrastructure.persistence.sqlalchemy.repository import (
    SqlAlchemyCollectionRepository,
    SqlAlchemyVacancyRepository,
)


class FakeRates:
    """Курсы для тестов: фиксированные, без сети."""

    RATES = {"USD": 90.0, "EUR": 100.0, "UZS": 0.007, "KZT": 0.18, "RSD": 0.77}

    def rub_rate(self, currency):
        return 1.0 if currency.value == "RUB" else self.RATES.get(currency.value)


@pytest.fixture
def rates():
    return FakeRates()


@pytest.fixture
def engine(tmp_path):
    engine = make_engine(str(tmp_path / "test.db"))
    yield engine
    engine.dispose()


@pytest.fixture
def collections(engine):
    return SqlAlchemyCollectionRepository(engine)


@pytest.fixture
def vacancies(engine):
    return SqlAlchemyVacancyRepository(engine)
