import sqlite3

c = sqlite3.connect("data/app.db")
rows = c.execute(
    "select source, title, substr(coalesce(description,''),1,150), url "
    "from vacancies where collection_id=37 and "
    "(lower(title) like '%курьер%' or lower(skills) like '%доставк%')"
).fetchall()
for src, title, desc, url in rows:
    print(src, "|", title[:50], "|", url)
    print("   ", desc.replace("\n", " ")[:140])
