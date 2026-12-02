import sqlite3

c = sqlite3.connect("data/app.db")
total = c.execute("select count(*) from vacancies where collection_id=33").fetchone()[0]
skills = c.execute(
    "select count(*) from vacancies where collection_id=33 and skills not in ('[]','')"
).fetchone()[0]
dates = c.execute(
    "select count(*) from vacancies where collection_id=33 and published_at is not null"
).fetchone()[0]
print("всего", total, "| с навыками", skills, "| с датой", dates)
