from pathlib import Path

PATH = Path("src/job_analytics/infrastructure/scrapers/hhlike.py")
src = PATH.read_text()

start = src.index("    def _collect(self, base, seen, items, max_pages, budget, on_progress):")
end = src.index("    def search(self, query, salary_from=None")

NEW = '''    def _collect(self, base, seen, items, max_pages, budget, on_progress):
        """Собирает всё по базовым параметрам.

        Потолок hh — 100 страниц по 20 карточек (2000 на запрос). Если вакансий
        больше, режем запрос по датам публикации: текст и фильтры те же, окна не
        пересекаются. Разрез по профессиям не используем: hh для части профессий
        отдаёт всю профессию, игнорируя текст (по python приезжали курьеры).
        """
        cap = max_pages * 20
        declared = self._count(base)
        self.declared_total = declared
        if declared is None or declared <= cap:
            used, total, _got = self._pages(base, seen, items, max_pages, budget)
            if total:
                self.declared_total = total
            return used
        return self._by_dates(base, seen, items, max_pages, budget, on_progress)

'''
src = src[:start] + NEW + src[end:]

# страж релевантности: деталь без упоминания запроса — не наша вакансия
old_tail = "        # после догрузки страниц знаем дату публикации — выкидываем старьё\\n        return [i for i in items if is_fresh(i.get(\\"published_at\\"))]"
new_tail = '''        # после догрузки знаем дату и текст: выкидываем старьё и то, что попало
        # в выдачу случайно (hh иногда подмешивает «похожие» вакансии)
        words = [w.lower() for w in query.split() if len(w) > 2]
        fresh = []
        for item in items:
            if not is_fresh(item.get("published_at")):
                continue
            description = (item.get("description") or "").lower()
            if words and description:
                blob = item["title"].lower() + " " + " ".join(item.get("skills") or []).lower()
                if not any(w in blob or w in description for w in words):
                    continue
            fresh.append(item)
        return fresh'''
if old_tail in src:
    src = src.replace(old_tail, new_tail)
    print("страж добавлен")
else:
    print("хвост не найден — правлю по индексу")
    idx = src.index("        # после догрузки страниц знаем дату публикации")
    src = src[:idx] + new_tail + "\n"
PATH.write_text(src)
print("патч применён")
