from pathlib import Path

PATH = Path("src/job_analytics/infrastructure/scrapers/hhlike.py")
src = PATH.read_text()

START = "    @staticmethod\n    def _fmt_day(day):"
END = "    def search(self, query, salary_from=None"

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

    def _by_dates(self, base, seen, items, max_pages, budget, on_progress=None):
        """Режет запрос по датам публикации: текст и фильтры те же, окна не
        пересекаются. Нужно, когда даже разрез по профессии больше 2000."""
        cap = max_pages * 20
        declared = self._count(base) or 0
        used = 0
        window = max(1, declared // 1500) if declared else 1
        cursor = datetime.now(timezone.utc).date() + timedelta(days=1)
        empty = 0
        for _ in range(120 // window + 2):
            if used >= budget:
                break
            start_day = cursor - timedelta(days=window)
            window_base = dict(base)
            window_base["date_from"] = self._fmt_day(start_day)
            window_base["date_to"] = self._fmt_day(cursor)
            u, _total, got = self._pages(window_base, seen, items, max_pages, budget - used)
            used += u
            if on_progress:
                on_progress(len(items), "%s—%s: +%d, всего %d"
                            % (self._fmt_day(start_day), self._fmt_day(cursor),
                               got, len(items)))
            if not got:
                empty += 1
                if empty >= 3:
                    break
            else:
                empty = 0
            cursor = start_day
        return used

    def _collect(self, base, seen, items, max_pages, budget, on_progress):
        """Собирает всё по базовым параметрам.

        Потолок hh — 100 страниц по 20 карточек, то есть 2000 на запрос. Если
        вакансий больше, режем запрос по профессиям: это та же выборка, но
        меньшими кусками. Профессию, которая сама не влезает в 2000, режем
        дополнительно по датам публикации.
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
        for role in self.roles():
            if used >= budget:
                break
            role_base = dict(base)
            role_base["professional_role"] = role
            role_count = self._count(role_base)
            if not role_count:
                continue
            if role_count <= cap:
                u, _total, _got = self._pages(role_base, seen, items, max_pages, budget - used)
                used += u
                if on_progress:
                    on_progress(len(items), "профессия %s: %d, всего %d из %d"
                                % (role, role_count, len(items), declared))
            else:
                used += self._by_dates(role_base, seen, items, max_pages,
                                       budget - used, on_progress)
        return used

'''

start = src.index(START)
end = src.index(END)
src = src[:start] + NEW + src[end:]
PATH.write_text(src)
print("патч применён")
