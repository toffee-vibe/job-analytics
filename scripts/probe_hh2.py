from job_analytics.infrastructure.scrapers.hhlike import hh

items = hh.search("fastapi", budget=200, detail_limit=0)
print("hh собрал:", len(items))
print("примеры:", [i["title"][:35] for i in items[:3]])
