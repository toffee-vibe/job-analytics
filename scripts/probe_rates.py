import httpx

for url in ("https://open.er-api.com/v6/latest/RUB",
            "https://www.cbr-xml-daily.ru/daily_json.js"):
    try:
        response = httpx.get(url, timeout=20)
        print(url, response.status_code, len(response.content))
        if "er-api" in url:
            data = response.json()
            rates = data.get("rates", {})
            print("  UZS:", rates.get("UZS"), "| KZT:", rates.get("KZT"),
                  "| USD:", rates.get("USD"), "| RSD:", rates.get("RSD"),
                  "| GEL:", rates.get("GEL"), "| TRY:", rates.get("TRY"))
        else:
            data = response.json()
            for code in ("UZS", "KZT", "USD", "EUR", "TRY", "RSD"):
                item = data["Valute"].get(code)
                if item:
                    print("  ", code, item["Value"], "за", item["Nominal"])
    except Exception as exc:  # noqa: BLE001
        print(url, "ошибка", exc)
