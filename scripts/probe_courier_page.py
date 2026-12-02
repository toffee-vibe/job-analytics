import re
import sqlite3

from job_analytics.infrastructure.scrapers.common import fetch, strip_tags

c = sqlite3.connect("data/app.db")
rows = c.execute(
    "select url, title from vacancies where collection_id=34 and lower(title) like '%курьер%' limit 3"
).fetchall()
for url, title in rows:
    page = strip_tags(fetch(url)).lower()
    print(title[:45], "| python в тексте:", "python" in page,
          "| 'питон':", "питон" in page, "| длина:", len(page))
