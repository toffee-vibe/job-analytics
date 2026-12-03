import sqlite3

c = sqlite3.connect("data/app.db")
rows = c.execute(
    "select source, title, salary_min, salary_max, currency, region, url "
    "from vacancies where salary_min >= 1000000 order by salary_min desc limit 12"
).fetchall()
print("крупных зарплат:", len(rows))
for row in rows:
    print(row[0], "|", row[1][:40], "|", row[2], "-", row[3], row[4], "|", (row[5] or "")[:40])
print("валюты:", c.execute("select currency, count(*) from vacancies group by currency").fetchall())
