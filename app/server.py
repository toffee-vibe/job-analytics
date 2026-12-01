import json
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from app import runner, store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")

TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    # ---------- helpers ----------
    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, rel):
        rel = unquote(rel)
        path = os.path.normpath(os.path.join(WEB, rel))
        if not path.startswith(WEB) or not os.path.isfile(path):
            return self.send_json({"error": "not found"}, 404)
        ext = os.path.splitext(path)[1]
        data = open(path, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", TYPES.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    @staticmethod
    def filters(qs):
        out = {}
        for k in ("salary_from", "salary_to", "q"):
            if k in qs:
                out[k] = qs[k][-1]
        for k in ("only_with_salary", "only_with_email"):
            if k in qs:
                out[k] = qs[k][-1] in ("1", "true", "on")
        out["skills"] = qs.get("skill", [])
        out["no_skills"] = qs.get("no_skill", [])
        out["companies"] = qs.get("company", [])
        out["no_companies"] = qs.get("no_company", [])
        return out

    # ---------- routes ----------
    def do_GET(self):
        u = urlparse(self.path)
        path = u.path
        q = parse_qs(u.query, keep_blank_values=True)
        try:
            if path in ("/", "/index.html"):
                return self.send_file("index.html")
            if path == "/api/sources":
                return self.send_json(runner.available_sources())
            if path == "/api/collections":
                return self.send_json(store.list_collections())
            m = re.fullmatch(r"/api/collections/(\d+)", path)
            if m:
                cid = int(m.group(1))
                col = store.get_collection(cid)
                if not col:
                    return self.send_json({"error": "not found"}, 404)
                data = store.analysis(cid, self.filters(q))
                data["collection"] = col
                return self.send_json(data)
            m = re.fullmatch(r"/api/collections/(\d+)/links", path)
            if m:
                cid = int(m.group(1))
                return self.send_json(store.vacancies(cid, self.filters(q)))
            if path.startswith("/web/"):
                return self.send_file(path[5:])
            if path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            return self.send_json({"error": "not found"}, 404)
        except Exception as e:
            return self.send_json({"error": str(e)}, 500)

    def do_DELETE(self):
        u = urlparse(self.path)
        m = re.fullmatch(r"/api/collections/(\d+)", u.path)
        if not m:
            return self.send_json({"error": "not found"}, 404)
        try:
            store.delete_collection(int(m.group(1)))
            return self.send_json({"deleted": int(m.group(1))})
        except Exception as e:
            return self.send_json({"error": str(e)}, 500)

    def do_POST(self):
        u = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        try:
            if u.path == "/api/collections":
                query = (body.get("query") or "").strip()
                if not query:
                    return self.send_json({"error": "нужен текстовый запрос"}, 400)
                sources = body.get("sources") or ["hh"]
                salary_from = body.get("salary_from")
                salary_from = int(salary_from) if salary_from not in (None, "") else None
                regions = [r for r in (body.get("regions") or []) if r.get("name")]
                names = [r["name"] for r in regions]
                title = query + (" · " + ", ".join(names[:3]) if names else "")
                cid = store.create_collection(
                    title, query, salary_from, bool(body.get("exclude_no_salary")),
                    sources, regions or None)
                threading.Thread(target=runner.run_collection, args=(cid,), daemon=True).start()
                return self.send_json({"id": cid}, 201)
            return self.send_json({"error": "not found"}, 404)
        except Exception as e:
            return self.send_json({"error": str(e)}, 500)


def main():
    store.db()
    port = int(os.environ.get("PORT", "8099"))
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("http://127.0.0.1:%d" % port, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
