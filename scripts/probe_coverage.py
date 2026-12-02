import sqlite3

c = sqlite3.connect("data/app.db")
for cid, in c.execute("select id from collections order by id desc limit 2").fetchall():
    total, with_skills, with_desc = c.execute(
        "select count(*), "
        "sum(case when skills not in ('[]','') then 1 else 0 end), "
        "sum(case when description is not null and description != '' then 1 else 0 end) "
        "from vacancies where collection_id=?", (cid,)).fetchone()
    print(f"сбор {cid}: всего {total}, с навыками {with_skills}, с описанием {with_desc}")
