import json
import urllib.parse

import httpx

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def api(params: dict) -> dict:
    url = "https://api.hh.ru/vacancies?" + urllib.parse.urlencode(params)
    response = httpx.get(url, headers={"User-Agent": UA, "HH-User-Agent": "job-analytics/1.0"}, timeout=25)
    response.raise_for_status()
    return response.json()


for params in ({"text": "python", "per_page": 100, "page": 0},
               {"text": "python", "per_page": 100, "page": 0,
                "date_from": "2026-11-01T00:00:00", "date_to": "2026-11-02T00:00:00"},
               {"text": "python", "per_page": 100, "page": 0,
                "date_from": "2026-11-20T00:00:00", "date_to": "2026-11-21T00:00:00"}):
    try:
        data = api(params)
    except Exception as exc:
        print(params, "ERR", exc)
        continue
    print({k: v for k, v in params.items() if k != "text"}, "-> found", data.get("found"),
          "| items", len(data.get("items", [])))
