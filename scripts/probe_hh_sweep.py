import sys

from job_analytics.infrastructure.scrapers.hhlike import hh

query = sys.argv[1] if len(sys.argv) > 1 else "python"
budget = int(sys.argv[2]) if len(sys.argv) > 2 else 2500
last = {"n": 0}


def progress(count, note):
    if count - last["n"] > 200 or "всего" in note:
        print(note, flush=True)
        last["n"] = count


items = hh.search(query, budget=budget, detail_limit=0, on_progress=progress)
print("ИТОГО:", len(items), "| hh заявляет:", hh.declared_total)
