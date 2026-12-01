import json
import os
import sqlite3
import threading
import time

DB_PATH = os.environ.get("JOB_DB", "data/app.db")

_lock = threading.RLock()
_conn = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS collections (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  query TEXT NOT NULL,
  salary_from INTEGER,
  exclude_no_salary INTEGER DEFAULT 0,
  region TEXT,
  sources TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'new',
  progress TEXT DEFAULT '',
  error TEXT,
  created_at TEXT NOT NULL,
  finished_at TEXT
);
CREATE TABLE IF NOT EXISTS vacancies (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  collection_id INTEGER NOT NULL,
  source TEXT NOT NULL,
  url TEXT NOT NULL,
  title TEXT NOT NULL,
  company TEXT,
  salary_min INTEGER,
  salary_max INTEGER,
  currency TEXT,
  email TEXT,
  description TEXT,
  skills TEXT,
  region TEXT,
  published_at TEXT,
  UNIQUE (collection_id, url)
);
CREATE INDEX IF NOT EXISTS idx_vac_collection ON vacancies (collection_id);
"""


def db():
    global _conn
    with _lock:
        if _conn is None:
            os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
            _conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA journal_mode=WAL")
            _conn.executescript(SCHEMA)
            try:  # миграция старых баз
                _conn.execute("ALTER TABLE collections ADD COLUMN region TEXT")
            except sqlite3.OperationalError:
                pass
            _conn.commit()
        return _conn


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def create_collection(title, query, salary_from, exclude_no_salary, sources, region=None):
    with _lock:
        c = db()
        cur = c.execute(
            "INSERT INTO collections (title, query, salary_from, exclude_no_salary, region, sources,"
            " status, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (title, query, salary_from, 1 if exclude_no_salary else 0,
             json.dumps(region, ensure_ascii=False) if region else None,
             json.dumps(sources), "new", now()),
        )
        c.commit()
        return cur.lastrowid


def set_status(cid, status, progress=None, error=None):
    with _lock:
        c = db()
        if progress is None:
            c.execute("UPDATE collections SET status=?, error=?, finished_at=? WHERE id=?",
                      (status, error, now() if status in ("done", "failed") else None, cid))
        else:
            c.execute("UPDATE collections SET status=?, progress=? WHERE id=?", (status, progress, cid))
        c.commit()


def add_vacancies(cid, rows):
    if not rows:
        return 0
    with _lock:
        c = db()
        before = c.total_changes
        c.executemany(
            "INSERT OR IGNORE INTO vacancies (collection_id, source, url, title, company, salary_min,"
            " salary_max, currency, email, description, skills, region, published_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(cid, r["source"], r["url"], r["title"], r.get("company"), r.get("salary_min"),
              r.get("salary_max"), r.get("currency"), r.get("email"), (r.get("description") or "")[:4000],
              json.dumps(r.get("skills") or [], ensure_ascii=False), r.get("region"), r.get("published_at"))
             for r in rows],
        )
        c.commit()
        return c.total_changes - before


def count_vacancies(cid):
    with _lock:
        return db().execute("SELECT COUNT(*) FROM vacancies WHERE collection_id=?", (cid,)).fetchone()[0]


def list_collections():
    with _lock:
        rows = db().execute(
            "SELECT c.*, (SELECT COUNT(*) FROM vacancies v WHERE v.collection_id=c.id) AS found"
            " FROM collections c ORDER BY c.id DESC").fetchall()
    return [dict(r) for r in rows]


def get_collection(cid):
    with _lock:
        row = db().execute(
            "SELECT c.*, (SELECT COUNT(*) FROM vacancies v WHERE v.collection_id=c.id) AS found"
            " FROM collections c WHERE c.id=?", (cid,)).fetchone()
    return dict(row) if row else None


def delete_collection(cid):
    with _lock:
        c = db()
        c.execute("DELETE FROM vacancies WHERE collection_id=?", (cid,))
        c.execute("DELETE FROM collections WHERE id=?", (cid,))
        c.commit()
        # возвращаем освободившееся место файлу
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        c.execute("VACUUM")


def vacancies(cid, f):
    sql = "SELECT * FROM vacancies WHERE collection_id=?"
    args = [cid]
    sql, args = _apply_filters(sql, args, f)
    with _lock:
        rows = db().execute(sql + " ORDER BY id DESC", args).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["skills"] = json.loads(d["skills"] or "[]")
        out.append(d)
    return out


def _apply_filters(sql, args, f):
    lo = f.get("salary_from")
    hi = f.get("salary_to")
    if lo not in (None, ""):
        sql += " AND COALESCE(salary_max, salary_min) >= ?"
        args.append(int(lo))
    if hi not in (None, ""):
        sql += " AND COALESCE(salary_min, salary_max) <= ?"
        args.append(int(hi))
    if f.get("only_with_salary"):
        sql += " AND salary_min IS NOT NULL"
    if f.get("only_with_email"):
        sql += " AND email IS NOT NULL AND email != ''"
    q = (f.get("q") or "").strip()
    if q:
        sql += " AND (title LIKE ? OR company LIKE ? OR skills LIKE ?)"
        args += ["%" + q + "%"] * 3
    companies = [c for c in (f.get("companies") or []) if c.strip()]
    if companies:
        sql += " AND (" + " OR ".join(["company LIKE ?"] * len(companies)) + ")"
        args += ["%" + c + "%" for c in companies]
    for company in f.get("no_companies") or []:
        sql += " AND (company IS NULL OR company NOT LIKE ?)"
        args.append("%" + company + "%")
    for skill in f.get("skills") or []:
        sql += " AND skills LIKE ?"
        args.append('%"' + skill + '"%')
    for skill in f.get("no_skills") or []:
        sql += " AND skills NOT LIKE ?"
        args.append('%"' + skill + '"%')
    return sql, args


def midpoint(v):
    lo, hi = v.get("salary_min"), v.get("salary_max")
    if lo and hi:
        return (lo + hi) / 2
    return lo or hi


def percentile(sorted_vals, p):
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * p
    lo = int(k)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def analysis(cid, f):
    rows = vacancies(cid, f)
    # в статистику идут только рублёвые зарплаты: иначе доллары и евро ломают медиану
    # нижняя отсечка: почасовка и подработки пролезают как "месячные" и ломают минимум
    sal = sorted(x for r in rows
                 if (r.get("currency") or "RUB") == "RUB"
                 for x in [midpoint(r)] if x and x >= 15000)
    tags = {}
    for r in rows:
        for t in r["skills"]:
            t = (t or "").strip()
            # мусорные обрывки разметки: одна буква, запятая, пустая строка
            if len(t) < 2 or len(t) > 40:
                continue
            tags[t] = tags.get(t, 0) + 1
    companies = {}
    for r in rows:
        name = (r.get("company") or "").strip()
        if name:
            companies[name] = companies.get(name, 0) + 1
    dist = {}
    for r in rows:
        dist[r["source"]] = dist.get(r["source"], 0) + 1
    return {
        "count": len(rows),
        "with_salary": len(sal),
        "salary": {
            "min": min(sal) if sal else None,
            "max": max(sal) if sal else None,
            "mean": round(sum(sal) / len(sal)) if sal else None,
            "median": round(percentile(sal, 0.5)) if sal else None,
            "p10": round(percentile(sal, 0.10)) if sal else None,
            "p25": round(percentile(sal, 0.25)) if sal else None,
            "p75": round(percentile(sal, 0.75)) if sal else None,
            "p90": round(percentile(sal, 0.90)) if sal else None,
        },
        "tags": sorted(({"name": k, "count": v, "share": round(v / len(rows) * 100, 1)}
                        for k, v in tags.items()), key=lambda t: -t["count"])[:20],
        "companies": sorted(({"name": k, "count": v} for k, v in companies.items()),
                            key=lambda t: -t["count"])[:20],
        "sources": dist,
        "vacancies": rows,
    }
