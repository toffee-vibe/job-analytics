import importlib
import json
import traceback

from app import store

SOURCES = {
    "hh": "app.sources.hh",
    "zarplata": "app.sources.zarplata",
    "habr": "app.sources.habr",
    "superjob": "app.sources.superjob",
    "rabota": "app.sources.rabota",
}


def available_sources():
    out = []
    for key, mod in SOURCES.items():
        try:
            m = importlib.import_module(mod)
            out.append({"key": key, "name": m.NAME})
        except Exception:
            continue
    return out


def run_collection(cid):
    col = store.get_collection(cid)
    if not col:
        return
    keys = json.loads(col["sources"])
    region = json.loads(col["region"]) if col.get("region") else None
    query = col["query"]
    salary_from = col["salary_from"]
    exclude = bool(col["exclude_no_salary"])
    store.set_status(cid, "running", progress="старт")
    errors = []
    try:
        for key in keys:
            mod = importlib.import_module(SOURCES[key])
            name = mod.NAME
            store.set_status(cid, "running", progress="%s: поиск" % name)

            def progress(found, note, _n=name):
                store.set_status(cid, "running",
                                 progress="%s: %s" % (_n, note))

            try:
                items = mod.search(query, salary_from=salary_from,
                                   exclude_no_salary=exclude, region=region,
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
