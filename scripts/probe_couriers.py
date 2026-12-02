import sqlite3

c = sqlite3.connect("data/app.db")
rows = c.execute(
    "select id, source, title, company, region, skills, substr(description,1,80) "
    "from vacancies where collection_id=34 and (lower(title) like '%курьер%' "
    "or lower(skills) like '%доставк%') limit 10"
).fetchall()
print("подозрительных:", len(rows))
for row in rows:
    print("-", row[2][:50], "|", row[3][:25], "|", row[5][:40], "|", row[6][:50])
