"""HTTP-слой: тонкий, только разбор запроса и сериализация ответа."""
from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from ...application.bus import Bus
from ...application.commands import DeleteCollection, StartCollection
from ...application.queries import CollectionAnalysisQuery, CollectionLinksQuery, ListCollections
from ...domain.errors import DomainError
from ...domain.vacancies.collection import Region
from ...domain.vacancies.filters import AnalysisFilters

TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}
MAX_BODY = 64 * 1024
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1"}

log = logging.getLogger("job_analytics.http")


class BadRequest(Exception):
    pass


def parse_filters(query: dict[str, list[str]]) -> AnalysisFilters:
    def first(name: str) -> str | None:
        values = query.get(name)
        return values[-1] if values else None

    def number(name: str) -> int | None:
        value = first(name)
        if not value:
            return None
        try:
            result = int(value)
        except ValueError as exc:
            raise BadRequest(f"параметр {name} должен быть числом") from exc
        if result < 0:
            raise BadRequest(f"параметр {name} не может быть отрицательным")
        return result

    def many(name: str, limit: int = 20) -> tuple[str, ...]:
        values = [v.strip() for v in query.get(name, []) if v.strip()]
        if len(values) > limit:
            raise BadRequest(f"слишком много значений в {name}")
        return tuple(v[:100] for v in values)

    return AnalysisFilters(
        salary_from=number("salary_from"),
        salary_to=number("salary_to"),
        only_with_salary=first("only_with_salary") in ("1", "true", "on"),
        only_with_email=first("only_with_email") in ("1", "true", "on"),
        query=(first("q") or "").strip()[:200],
        skills=many("skill"),
        excluded_skills=many("no_skill"),
        companies=many("company"),
        excluded_companies=many("no_company"),
    )


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 15
    commands: Bus
    queries: Bus
    sources: list[dict]
    static_dir: str

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        log.info("%s %s", self.address_string(), fmt % args)

    # ---------- проверки ----------
    def host_allowed(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0].strip("[]")
        return not host or host in ALLOWED_HOSTS

    def origin_allowed(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        parsed = urlparse(origin)
        return parsed.hostname in ALLOWED_HOSTS

    # ---------- ответы ----------
    def send_json(self, payload, code: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def fail(self, message: str, code: int = 400) -> None:
        self.send_json({"error": message}, code)

    def send_file(self, relative: str) -> None:
        root = os.path.realpath(self.static_dir)
        if "\x00" in relative:
            return self.fail("not found", 404)
        target = os.path.realpath(os.path.join(root, unquote(relative)))
        if os.path.commonpath([root, target]) != root or not os.path.isfile(target):
            return self.fail("not found", 404)
        if os.path.splitext(target)[1] not in TYPES:
            return self.fail("not found", 404)
        data = open(target, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", TYPES[os.path.splitext(target)[1]])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def read_body(self) -> dict:
        length = self.headers.get("Content-Length")
        if length is None:
            raise BadRequest("нужен Content-Length")
        try:
            size = int(length)
        except ValueError as exc:
            raise BadRequest("некорректный Content-Length") from exc
        if size <= 0 or size > MAX_BODY:
            raise BadRequest("недопустимый размер тела")
        raw = self.rfile.read(size)
        try:
            body = json.loads(raw or b"{}")
        except json.JSONDecodeError as exc:
            raise BadRequest("тело запроса — не JSON") from exc
        if not isinstance(body, dict):
            raise BadRequest("ожидался JSON-объект")
        return body

    # ---------- маршруты ----------
    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query, keep_blank_values=True)
        try:
            if not self.host_allowed():
                return self.fail("forbidden host", 403)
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
                    return self.fail("сбор не найден", 404)
                return self.send_json(asdict(view))

            match = re.fullmatch(r"/api/collections/(\d+)/links", path)
            if match:
                rows = self.queries.dispatch(CollectionLinksQuery(int(match.group(1)), parse_filters(query)))
                if rows is None:
                    return self.fail("сбор не найден", 404)
                return self.send_json([asdict(v) for v in rows])

            if path.startswith("/web/"):
                return self.send_file(path[5:])
            if path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            return self.fail("not found", 404)
        except BadRequest as exc:
            return self.fail(str(exc), 400)
        except DomainError as exc:
            return self.fail(str(exc), 400)
        except Exception:  # noqa: BLE001
            log.exception("GET %s", path)
            return self.fail("внутренняя ошибка", 500)

    def do_POST(self) -> None:  # noqa: N802
        try:
            if not self.origin_allowed() or not self.host_allowed():
                return self.fail("forbidden", 403)
            if urlparse(self.path).path != "/api/collections":
                return self.fail("not found", 404)
            body = self.read_body()

            query = str(body.get("query") or "").strip()
            if not 1 <= len(query) <= 200:
                return self.fail("нужен запрос длиной до 200 символов", 422)
            sources = body.get("sources") or []
            known = {s["key"] for s in self.sources}
            if not isinstance(sources, list) or not sources:
                return self.fail("не выбрана ни одна площадка", 422)
            unknown = [s for s in sources if not isinstance(s, str) or s not in known]
            if unknown:
                return self.fail(f"неизвестные площадки: {', '.join(map(str, unknown))}", 422)
            regions = body.get("regions") or []
            if not isinstance(regions, list):
                return self.fail("regions должен быть списком", 422)
            parsed_regions = []
            for item in regions:
                if not isinstance(item, dict) or not str(item.get("name") or "").strip():
                    return self.fail("у региона должно быть имя", 422)
                parsed_regions.append(Region(
                    country=str(item.get("country") or "RU"),
                    name=str(item["name"])[:100],
                    area=str(item["area"]) if item.get("area") else None,
                ))
            salary_from = body.get("salary_from")
            if salary_from not in (None, ""):
                try:
                    salary_from = int(salary_from)
                except (TypeError, ValueError):
                    return self.fail("salary_from должен быть числом", 422)
                if salary_from < 0:
                    return self.fail("salary_from не может быть отрицательным", 422)
            else:
                salary_from = None

            collection_id = self.commands.dispatch(StartCollection(
                query=query,
                sources=tuple(sources),
                regions=tuple(parsed_regions),
                salary_from=salary_from,
                exclude_no_salary=bool(body.get("exclude_no_salary")),
            ))
            return self.send_json({"id": collection_id}, 201)
        except BadRequest as exc:
            return self.fail(str(exc), 400)
        except DomainError as exc:
            return self.fail(str(exc), 400)
        except Exception:  # noqa: BLE001
            log.exception("POST %s", self.path)
            return self.fail("внутренняя ошибка", 500)

    def do_DELETE(self) -> None:  # noqa: N802
        try:
            if not self.origin_allowed() or not self.host_allowed():
                return self.fail("forbidden", 403)
            match = re.fullmatch(r"/api/collections/(\d+)", urlparse(self.path).path)
            if not match:
                return self.fail("not found", 404)
            deleted = self.commands.dispatch(DeleteCollection(int(match.group(1))))
            if not deleted:
                return self.fail("сбор не найден", 404)
            return self.send_json({"deleted": int(match.group(1))})
        except Exception:  # noqa: BLE001
            log.exception("DELETE %s", self.path)
            return self.fail("внутренняя ошибка", 500)


def serve(commands: Bus, queries: Bus, sources: list[dict], static_dir: str,
          host: str = "127.0.0.1", port: int = 8099) -> None:
    Handler.commands = commands
    Handler.queries = queries
    Handler.sources = sources
    Handler.static_dir = static_dir
    server = ThreadingHTTPServer((host, port), Handler)
    log.info("listening on http://%s:%d", host, port)
    print(f"http://{host}:{port}", flush=True)
    server.serve_forever()
