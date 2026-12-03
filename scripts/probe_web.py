import sqlite3

c = sqlite3.connect("data/app.db")
rows = c.execute(
    "select title, salary_min, salary_max, currency, region, url from vacancies "
    "where title like '%Web разработчик%' and salary_min > 1000000 limit 5").fetchall()
for row in rows:
    print(row[0][:35], "|", row[1], row[2], row[3], "|", (row[4] or "")[:40])
    print("   ", row[5])
