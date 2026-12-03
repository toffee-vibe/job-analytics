"""Навыки по тексту вакансии.

hh перестал отдавать блок «Ключевые навыки» в разметке, поэтому считаем
упоминания по названию и описанию. Словарь — типовые технологии и инструменты;
сопоставление по целому слову, чтобы «java» не находилось внутри «javascript».
"""
from __future__ import annotations

import re

# каноническое имя -> варианты написания
LEXICON: dict[str, tuple[str, ...]] = {
    "Python": ("python",),
    "Java": ("java",),
    "JavaScript": ("javascript", "js"),
    "TypeScript": ("typescript", "ts"),
    "C++": ("c++", "cpp"),
    "C#": ("c#", "csharp", ".net"),
    "Go": ("golang",),
    "Kotlin": ("kotlin",),
    "Swift": ("swift",),
    "Rust": ("rust",),
    "PHP": ("php",),
    "Ruby": ("ruby",),
    "Scala": ("scala",),
    "1С": ("1с", "1c"),
    "SQL": ("sql",),
    "PostgreSQL": ("postgresql", "postgres", "postgre"),
    "MySQL": ("mysql",),
    "Oracle": ("oracle",),
    "MongoDB": ("mongodb", "mongo"),
    "Redis": ("redis",),
    "ClickHouse": ("clickhouse",),
    "Kafka": ("kafka",),
    "RabbitMQ": ("rabbitmq",),
    "Elasticsearch": ("elasticsearch", "elastic search"),
    "Docker": ("docker",),
    "Kubernetes": ("kubernetes", "k8s"),
    "Linux": ("linux",),
    "Git": ("git",),
    "CI/CD": ("ci/cd", "cicd", "ci cd"),
    "REST": ("rest api", "restful", "rest-api"),
    "GraphQL": ("graphql",),
    "gRPC": ("grpc",),
    "FastAPI": ("fastapi",),
    "Django": ("django",),
    "Flask": ("flask",),
    "aiohttp": ("aiohttp",),
    "asyncio": ("asyncio",),
    "Celery": ("celery",),
    "Pandas": ("pandas",),
    "NumPy": ("numpy",),
    "PyTorch": ("pytorch",),
    "TensorFlow": ("tensorflow",),
    "scikit-learn": ("scikit-learn", "sklearn", "scikit learn"),
    "Airflow": ("airflow",),
    "Spark": ("spark", "pyspark"),
    "Hadoop": ("hadoop",),
    "ML": ("ml", "machine learning", "машинное обучение"),
    "NLP": ("nlp",),
    "React": ("react", "reactjs", "react.js"),
    "Vue": ("vue", "vuejs", "vue.js"),
    "Angular": ("angular",),
    "Node.js": ("node.js", "nodejs", "node"),
    "HTML": ("html",),
    "CSS": ("css",),
    "1C-Битрикс": ("bitrix", "битрикс"),
    "AWS": ("aws", "amazon web services"),
    "Azure": ("azure",),
    "GCP": ("gcp", "google cloud"),
    "Terraform": ("terraform",),
    "Ansible": ("ansible",),
    "Nginx": ("nginx",),
    "Jira": ("jira",),
    "Agile": ("agile", "скрам", "scrum", "kanban", "канбан"),
}


def _pattern(alias: str) -> re.Pattern[str]:
    escaped = re.escape(alias)
    return re.compile(r"(?<![\w+#])" + escaped + r"(?![\w+#])", re.IGNORECASE)


_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    name: [_pattern(alias) for alias in aliases] for name, aliases in LEXICON.items()
}

# «Go» и «ML» — короткие и шумные: для них требуем отдельного слова в тексте
_NOISY = {"Go", "ML", "REST", "Git", "SQL", "Java", "C#", "CSS", "NLP"}


_CANONICAL = {
    alias.casefold(): name
    for name, aliases in LEXICON.items() for alias in (name, *aliases)
}


def canonical_skill(name: str) -> str:
    """«Clickhouse», «PANDAS», «python» -> канонические «ClickHouse», «Pandas», «Python»."""
    cleaned = (name or "").strip()
    if not cleaned:
        return cleaned
    return _CANONICAL.get(cleaned.casefold(), cleaned)


def extract_skills(text: str, limit: int = 20) -> list[str]:
    """Возвращает канонические названия навыков, упомянутых в тексте."""
    if not text:
        return []
    lowered = text.lower()
    found: list[str] = []
    for name, patterns in _PATTERNS.items():
        if name in _NOISY:
            continue
        if any(pattern.search(lowered) for pattern in patterns):
            found.append(name)
    for name in _NOISY:
        patterns = _PATTERNS[name]
        if any(pattern.search(lowered) for pattern in patterns):
            found.append(name)
    return found[:limit]
