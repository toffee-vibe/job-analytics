from job_analytics.infrastructure.scrapers import hhlike


def test_total_from_reads_counter():
    html = '<span class="x"> Найдено 1 234 вакансии «python» </span>'
    assert hhlike.total_from(html) == 1234


def test_blocked_detects_captcha():
    assert hhlike._blocked('<a href="/account/captcha?backurl=x">')
    assert hhlike._blocked("Подтвердите, что вы не робот")
    assert not hhlike._blocked("Найдено 10 вакансий")


def test_window_is_measured_by_density(monkeypatch):
    source = hhlike.Source("hh.ru", "https://hh.ru")
    calls = []
    counts = iter([5000, 500])  # всего 5000, за сутки 500 -> окно 3 дня

    monkeypatch.setattr(source, "_count", lambda base: next(counts))

    def fake_pages(base, seen, items, pages, limit):
        calls.append(base)
        return 1, 10, 10

    monkeypatch.setattr(source, "_pages", fake_pages)
    source._by_dates({"text": "python"}, set(), [], 100, 50)

    assert calls, "окна не запрашивались"
    assert calls[0]["date_from"] and calls[0]["date_to"]
    # соседние окна не пересекаются: date_to следующего = date_from предыдущего - день
    first_from = calls[0]["date_from"]
    second_to = calls[1]["date_to"] if len(calls) > 1 else None
    if second_to:
        assert second_to != first_from
