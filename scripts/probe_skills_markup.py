import re
import sqlite3

from job_analytics.infrastructure.scrapers.common import fetch

c = sqlite3.connect("data/app.db")
url = c.execute("select url from vacancies where collection_id=38 and source='hh.ru' limit 1").fetchone()[0]
html = fetch(url)
for needle in ("keySkills", "key_skills", "Навыки", "skills"):
    print(needle, "->", html.count(needle))
match = re.search(r"Навыки.{0,300}", html, re.S)
text = match.group(0)[:300] if match else "нет блока"
print(text.replace("\n", " "))
