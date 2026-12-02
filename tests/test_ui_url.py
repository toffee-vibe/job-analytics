from job_analytics.presentation.ui.app import as_int, build_url

STATE = {
    "tab": "analysis", "q": "python", "inside": ["title", "skills"],
    "salary_from": "", "salary_to": "", "only_salary": False,
    "skills": [], "no_skills": [], "companies": [], "no_companies": [],
}


def test_numbers_are_ints_even_when_float():
    assert as_int("300000.0") == 300000
    assert as_int(300000.5) == 300000
    assert as_int("") is None
    assert as_int(None) is None
    assert as_int("abc") is None


def test_salary_survives_in_url():
    url = build_url(STATE, salary_from=300000.0, salary_to=500000)
    assert "salary_from=300000" in url
    assert "salary_to=500000" in url
    assert "300000.0" not in url


def test_all_skills_are_in_url():
    url = build_url(STATE, skills=["Python", "Django"], no_skills=["PHP"])
    assert "skill=Python" in url and "skill=Django" in url
    assert "no_skill=PHP" in url


def test_tab_and_query_in_url():
    url = build_url(STATE, tab="links", q="django")
    assert url.startswith("/?tab=links")
    assert "q=django" in url
