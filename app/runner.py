import importlib
import json
import traceback

from app import store

# ключ -> (модуль, страна)
SOURCES = {
    "hh": ("app.sources.hh", "RU"),
    "zarplata": ("app.sources.zarplata", "RU"),
    "habr": ("app.sources.habr", "RU"),
    "superjob": ("app.sources.superjob", "RU"),
    "rabota": ("app.sources.rabota", "RU"),
    "telegram": ("app.sources.telegram", "RU"),
    "infostud": ("app.sources.serbia", "RS"),
    "isbul": ("app.sources.turkey", "TR"),
    "remoteok": ("app.sources.remoteok", "AM"),
    "remotive": ("app.sources.remotive", "AM"),
    "himalayas": ("app.sources.himalayas", "AM"),
    "jobicy": ("app.sources.jobicy", "AM"),
    "arbeitnow": ("app.sources.arbeitnow", "EU"),
    "bsj": ("app.sources.berlinstartupjobs", "EU"),
    "nomads": ("app.sources.nomads", "AM"),
    "wwr": ("app.sources.wwr", "AM"),
}

ZONES = {"CIS": ["RU"], "EU": ["RS", "EU"], "AM": ["AM"]}


def available_sources():
    out = []
    for key, (mod, country) in SOURCES.items():
        try:
            m = importlib.import_module(mod)
            out.append({"key": key, "name": m.NAME, "country": country})
        except Exception:
            continue
    return out


def run_collection(cid):
    col = store.get_collection(cid)
    if not col:
        return
    keys = json.loads(col["sources"])
    regions = json.loads(col["region"]) if col.get("region") else []
    countries = {r.get("country") for r in regions if r.get("country")}
    areas = [r["area"] for r in regions if r.get("area")]
    ctx = {"countries": sorted(countries), "areas": areas,
           "name": regions[0].get("name") if len(regions) == 1 else None}
    query = col["query"]
    salary_from = col["salary_from"]
    exclude = bool(col["exclude_no_salary"])
    store.set_status(cid, "running", progress="старт")
    errors = []
    try:
        for key in keys:
            mod_path, country = SOURCES[key]
            if countries and country not in countries:
                continue
            mod = importlib.import_module(mod_path)
            name = mod.NAME
            store.set_status(cid, "running", progress="%s: поиск" % name)

            def progress(found, note, _n=name):
                store.set_status(cid, "running", progress="%s: %s" % (_n, note))

            try:
                items = mod.search(query, salary_from=salary_from,
                                   exclude_no_salary=exclude, region=ctx,
                                   on_progress=progress)
            except Exception as e:
                errors.append("%s: %s" % (name, e))
                continue
            added = store.add_vacancies(cid, items)
            store.set_status(cid, "running",
                             progress="%s: +%d, всего %d" % (name, added, store.count_vacancies(cid)))
    except Exception:
        store.set_status(cid, "failed", error=traceback.format_exc(limit=3))
        return

    if errors and store.count_vacancies(cid) == 0:
        store.set_status(cid, "failed", error="; ".join(errors))
    else:
        store.set_status(cid, "done", error="; ".join(errors) or None)
