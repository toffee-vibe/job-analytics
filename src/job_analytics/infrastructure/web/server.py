"""HTTP-слой: тонкий, только разбор запроса и сериализация ответа."""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from ...application.bus import Bus
from ...application.commands import DeleteCollection, StartCollection
from ...application.queries import CollectionAnalysisQuery, CollectionLinksQuery, ListCollections
from ...domain.vacancies.collection import Region
from ...domain.vacancies.filters import AnalysisFilters

TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}


def parse_filters(query: dict[str, list[str]]) -> AnalysisFilters:
    def first(name: str) -> str | None:
        values = query.get(name)
        return values[-1] if values else None

    def number(name: str) -> int | None:
        value = first(name)
        return int(value) if value and value.isdigit() else None

    return AnalysisFilters(
        salary_from=number("salary_from"),
        salary_to=number("salary_to"),
        only_with_salary=first("only_with_salary") in ("1", "true", "on"),
        only_with_email=first("only_with_email") in ("1", "true", "on"),
        query=(first("q") or "").strip(),
        skills=tuple(query.get("skill", [])),
        excluded_skills=tuple(query.get("no_skill", [])),
        companies=tuple(query.get("company", [])),
        excluded_companies=tuple(query.get("no_company", [])),
    )


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    commands: Bus
    queries: Bus
    sources: list[dict]
    static_dir: str

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        pass

    # ---------- ответы ----------
    def send_json(self, payload, code: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, relative: str) -> None:
        path = os.path.normpath(os.path.join(self.static_dir, unquote(relative)))
        if not path.startswith(self.static_dir) or not os.path.isfile(path):
            return self.send_json({"error": "not found"}, 404)
        data = open(path, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", TYPES.get(os.path.splitext(path)[1], "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    # ---------- маршруты ----------
    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query, keep_blank_values=True)
        try:
            if path in ("/", "/index.html"):
                return self.send_file("index.html")
            if path == "/api/sources":
                return self.send_json(self.sources)
            if path == "/api/collections":
                return self.send_json([asdict(v) for v in self.queries.dispatch(ListCollections())])

            match = re.fullmatch(r"/api/collections/(\d+)", path)
            if match:
                view = self.queries.dispatch(CollectionAnalysisQuery(int(match.group(1)), parse_filters(query)))
                if view is None:
                    return self.send_json({"error": "not found"}, 404)
                payload = asdict(view)
                payload.pop("vacancies", None)  # список вакансий отдаём отдельным запросом
                return self.send_json(payload)

            match = re.fullmatch(r"/api/collections/(\d+)/links", path)
            if match:
                rows = self.queries.dispatch(CollectionLinksQuery(int(match.group(1)), parse_filters(query)))
                if rows is None:
                    return self.send_json({"error": "not found"}, 404)
                return self.send_json([asdict(v) for v in rows])

            if path.startswith("/web/"):
                return self.send_file(path[5:])
            if path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            return self.send_json({"error": "not found"}, 404)
        except Exception as exc:  # noqa: BLE001
            return self.send_json({"error": str(exc)}, 500)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        try:
            if parsed.path != "/api/collections":
                return self.send_json({"error": "not found"}, 404)
            regions = tuple(
                Region(country=r.get("country", "RU"), name=r.get("name", ""), area=r.get("area"))
                for r in body.get("regions") or [] if r.get("name")
            )
            salary_from = body.get("salary_from")
            collection_id = self.commands.dispatch(StartCollection(
                query=(body.get("query") or "").strip(),
                sources=tuple(body.get("sources") or ()),
                regions=regions,
                salary_from=int(salary_from) if salary_from else None,
                exclude_no_salary=bool(body.get("exclude_no_salary")),
            ))
            return self.send_json({"id": collection_id}, 201)
        except Exception as exc:  # noqa: BLE001
            return self.send_json({"error": str(exc)}, 400)

    def do_DELETE(self) -> None:  # noqa: N802
        match = re.fullmatch(r"/api/collections/(\d+)", urlparse(self.path).path)
        if not match:
            return self.send_json({"error": "not found"}, 404)
        try:
            self.commands.dispatch(DeleteCollection(int(match.group(1))))
            return self.send_json({"deleted": int(match.group(1))})
        except Exception as exc:  # noqa: BLE001
            return self.send_json({"error": str(exc)}, 500)


def serve(commands: Bus, queries: Bus, sources: list[dict], static_dir: str,
          host: str = "127.0.0.1", port: int = 8099) -> None:
    Handler.commands = commands
    Handler.queries = queries
    Handler.sources = sources
    Handler.static_dir = static_dir
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"http://{host}:{port}", flush=True)
    server.serve_forever()
