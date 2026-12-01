from job_analytics.infrastructure.scrapers.linkedin_jobs import parse_cards
from job_analytics.infrastructure.scrapers.linkedin_posts import decode_redirect, parse_results

JOB_HTML = """
<li>
  <div class="base-card base-search-card">
    <a class="base-card__full-link" href="https://www.linkedin.com/jobs/view/123?refId=abc"></a>
    <h3 class="base-search-card__title"> Python Developer </h3>
    <h4 class="base-search-card__subtitle"> Acme </h4>
    <span class="job-search-card__location"> Moscow, Russia </span>
    <time datetime="2026-11-20"></time>
  </div>
</li>
"""

POST_HTML = """
<div class="result">
  <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.linkedin.com%2Fposts%2Fjohn_doe%2Factivity-123%2F">Hiring Python devs</a>
  <a class="result__snippet">We are hiring a backend engineer.</a>
</div>
"""


def test_parse_job_cards():
    items = parse_cards(JOB_HTML)
    assert len(items) == 1
    job = items[0]
    assert job["url"] == "https://www.linkedin.com/jobs/view/123"
    assert job["title"] == "Python Developer"
    assert job["company"] == "Acme"
    assert job["region"] == "Moscow, Russia"
    assert job["published_at"] == "2026-11-20"


def test_parse_cards_ignores_foreign_links():
    assert parse_cards("<a href='https://example.com/jobs/view/1'>x</a>") == []


def test_decode_redirect():
    href = "//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.linkedin.com%2Fposts%2Fa%2Fb%2F"
    assert decode_redirect(href) == "https://www.linkedin.com/posts/a/b/"


def test_decode_keeps_direct_links():
    url = "https://www.linkedin.com/posts/123"
    assert decode_redirect(url) == url


def test_parse_posts():
    items = parse_results(POST_HTML)
    assert len(items) == 1
    post = items[0]
    assert post["url"] == "https://www.linkedin.com/posts/john_doe/activity-123/"
    assert post["title"] == "Hiring Python devs"
    assert "backend engineer" in post["description"]


def test_posts_fallback_without_markup():
    html = '<a href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.linkedin.com%2Fposts%2Fx%2Fy%2F">link</a>'
    items = parse_results(html)
    assert [item["url"] for item in items] == ["https://www.linkedin.com/posts/x/y/"]
