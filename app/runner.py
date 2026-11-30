import importlib
import json
import traceback

from app import store

SOURCES = {
    "hh": "app.sources.hh",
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
                                 progress="%s: %s (%d)" % (_n, note, found))

            try:
                items = mod.search(query, salary_from=salary_from,
                                   exclude_no_salary=exclude, on_progress=progress)
            except Exception as e:
                errors.append("%s: %s" % (name, e))
                continue
            store.add_vacancies(cid, items)
            store.set_status(cid, "running",
                             progress="%s: сохранено %d" % (name, store.count_vacancies(cid)))
    except Exception:
        store.set_status(cid, "failed", error=traceback.format_exc(limit=3))
        return

    if errors and store.count_vacancies(cid) == 0:
        store.set_status(cid, "failed", error="; ".join(errors))
    else:
        store.set_status(cid, "done", error="; ".join(errors) or None)
