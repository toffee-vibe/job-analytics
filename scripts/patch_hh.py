from pathlib import Path

PATH = Path("src/job_analytics/infrastructure/scrapers/hhlike.py")
src = PATH.read_text()

START = "    def search(self, query, salary_from=None"
END = "        items = finalize(items, salary_from"

NEW = '''    @staticmethod
    def _fmt_day(day):
        return day.strftime("%d.%m.%Y")

    def _count(self, base):
        params = dict(base)
        params["page"] = "0"
        try:
            html = fetch(self.base + "/search/vacancy?" + urllib.parse.urlencode(params))
        except Exception as exc:  # noqa: BLE001
            self.last_error = str(exc)
            return None
        return total_from(html)

    def _by_roles(self, base, seen, items, budget):
        """Последний разрез: даже сутки не влезают в 2000 — идём по профессиям."""
        used, got = 0, 0
        for role in self.roles():
            if used >= budget:
                break
            role_base = dict(base)
            role_base["professional_role"] = role
            u, _total, g = self._pages(role_base, seen, items, 100, budget - used)
            used += u
            got += g
        return got

    def _collect(self, base, seen, items, max_pages, budget, on_progress):
        """Собирает всё по базовым параметрам.

        hh отдаёт максимум 100 страниц по 20 карточек — 2000 на запрос. Если
        вакансий больше, режем запрос по датам публикации: текст и фильтры те же,
        окна не пересекаются. Плотное окно режем по дням, плотный день — по
        профессиям.
        """
        cap = max_pages * 20
        declared = self._count(base)
        self.declared_total = declared
        if declared is None or declared <= cap:
            used, total, _got = self._pages(base, seen, items, max_pages, budget)
            if total:
                self.declared_total = total
            return used

        used = 0
        window = max(1, declared // 1500)
        cursor = datetime.now(timezone.utc).date() + timedelta(days=1)
        empty = 0
        for _ in range(120 // window + 2):
            if used >= budget:
                break
            start_day = cursor - timedelta(days=window)
            window_base = dict(base)
            window_base["date_from"] = self._fmt_day(start_day)
            window_base["date_to"] = self._fmt_day(cursor)
            u, total, got = self._pages(window_base, seen, items, max_pages, budget - used)
            used += u
            if total and total > cap:
                day = cursor
                while day > start_day and used < budget:
                    prev = day - timedelta(days=1)
                    day_base = dict(base)
                    day_base["date_from"] = self._fmt_day(prev)
                    day_base["date_to"] = self._fmt_day(day)
                    du, dtotal, dgot = self._pages(day_base, seen, items, max_pages, budget - used)
                    used += du
                    got += dgot
                    if dtotal and dtotal > cap:
                        got += self._by_roles(day_base, seen, items, budget - used)
                    day = prev
            if on_progress:
                on_progress(len(items), "%s—%s: +%d, всего %d из %s"
                            % (self._fmt_day(start_day), self._fmt_day(cursor),
                               got, len(items), declared))
            if not got:
                empty += 1
                if empty >= 3:
                    break
            else:
                empty = 0
            cursor = start_day
        return used

    def search(self, query, salary_from=None, exclude_no_salary=False, region=None,
               on_progress=None, max_pages=100, detail_limit=500, budget=2500):
        items, seen, used = [], set(), 0
        areas = (region or {}).get("areas") or []
        # региональный обход — только для выбранных пользователем городов: в мелких
        # регионах hh игнорирует text и отдаёт «похожие» вакансии
        area_ids = list(areas) if areas else [None]

        for area in area_ids:
            if used >= budget:
                break
            base = {"text": query, "items_on_page": "20"}
            if area:
                base["area"] = area
            if salary_from:
                base["salary"] = str(salary_from)
            if exclude_no_salary:
                base["only_with_salary"] = "true"
            used += self._collect(base, seen, items, max_pages, budget - used, on_progress)

'''

start = src.index(START)
end = src.index(END)
src = src[:start] + NEW + src[end:]
if "from datetime import datetime" not in src:
    src = src.replace("import urllib.parse\n", "import urllib.parse\nfrom datetime import datetime, timedelta, timezone\n", 1)
PATH.write_text(src)
print("патч применён")
