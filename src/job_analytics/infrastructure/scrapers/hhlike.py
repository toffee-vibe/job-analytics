import re
import time
import urllib.parse
from datetime import datetime, timedelta, timezone

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from .common import EMAIL_RE, finalize, fetch, fetch_json, is_fresh, strip_tags


def _blocked(html):
    """hh вместо выдачи отдаёт капчу — это ошибка источника, а не «нет вакансий»."""
    return "account/captcha" in html or "Подтвердите, что вы не робот" in html


def total_from(html):
    """Счётчик «найдено N вакансий». Ищем по сырому HTML: в разметке число
    лежит внутри вложенных тегов и после очистки склеивается с соседним текстом."""
    for match in re.finditer(r"(\d[\d\s\u00a0]{2,})\s*ваканси", html):
        try:
            value = int(match.group(1).replace("\u00a0", "").replace(" ", ""))
        except ValueError:
            continue
        if value >= 0:
            return value
    return None


class Source:
    def __init__(self, name, base, sweep=False):
        self.name = name
        self.base = base
        self.sweep = sweep
        self._areas = None
        self._roles = None
        self.declared_total = None
        self.last_error = None

    def areas(self):
        """На один запрос hh отдаёт 2000 вакансий (100 страниц по 20), поэтому
        запрос гоняется по регионам и странам и склеивается по URL.
        Россия разбивается на регионы, остальные страны берутся целиком."""
        if self._areas is None:
            out = []
            try:
                countries = fetch_json("https://api.hh.ru/areas")
                for c in countries:
                    if c.get("id") == "113":
                        out.extend(a["id"] for a in c.get("areas", []))
                    elif c.get("areas"):
                        out.append(c["id"])
            except Exception:
                return []  # не кэшируем неудачу: следующий сбор попробует снова
            self._areas = out
        return self._areas

    def roles(self):
        """Профессии hh — второй разрез, когда даже регион упирается в 2000."""
        if self._roles is None:
            try:
                data = fetch_json("https://api.hh.ru/professional_roles")
                roles = [str(role["id"]) for c in data.get("categories", [])
                         for role in c.get("roles", [])]
            except Exception:
                return []
            self._roles = roles
        return self._roles

    def _pages(self, base, seen, items, pages, limit):
        used, total, got = 0, None, 0
        self.last_error = None
        failures = 0
        for page in range(pages):
            if used >= limit:
                break
            params = dict(base)
            params["page"] = str(page)
            used += 1
            html = None
            # одна упавшая страница не должна обнулять весь сбор: пробуем ещё раз,
            # а если не вышло — идём к следующей, пока не поймаем три ошибки подряд
            for attempt in range(2):
                try:
                    html = fetch(self.base + "/search/vacancy?" + urllib.parse.urlencode(params))
                    failures = 0
                    break
                except Exception as exc:  # noqa: BLE001
                    self.last_error = str(exc)
                    if attempt == 0:
                        time.sleep(2)
            if html is None:
                failures += 1
                if failures >= 3:
                    break
                continue
            if _blocked(html):
                self.last_error = "hh показывает капчу"
                break
            if total is None:
                total = total_from(html)
            blocks = html.split('data-qa="vacancy-serp__vacancy"')
            if len(blocks) <= 1:
                break
            new = 0
            for block in blocks[1:]:
                link = re.search(r'href="(https?://[^"]*/vacancy/\d+[^"]*)"', block)
                if link:
                    url_v = link.group(1).split("?")[0]
                else:
                    link = re.search(r'href="(/vacancy/\d+[^"]*)"', block)
                    if not link:
                        continue
                    url_v = self.base + link.group(1).split("?")[0]
                if url_v in seen:
                    continue
                tmatch = re.search(r'data-qa="serp-item__title-text"[^>]*>(.*?)</span>', block, re.S)
                title = strip_tags(tmatch.group(1)) if tmatch else ""
                if not title:
                    continue
                seen.add(url_v)
                new += 1
                ematch = re.search(r'data-qa="vacancy-serp__vacancy-employer-text"[^>]*>(.*?)</span>', block, re.S)
                amatch = re.search(r'data-qa="vacancy-serp__vacancy-address"[^>]*>(.*?)</span>', block, re.S)
                lo, hi, cur = salary_from_block(block)
                items.append({
                    "source": self.name, "url": url_v, "title": title,
                    "company": strip_tags(ematch.group(1)) if ematch else "",
                    "salary_min": lo, "salary_max": hi, "currency": cur,
                    "region": strip_tags(amatch.group(1)) if amatch else None,
                    "email": None, "description": "", "skills": [], "published_at": None,
                })
            got += new
            if new == 0:
                break
            # hh не всегда уважает text в небольших регионах: на глубоких страницах
            # он подсовывает «похожие» вакансии. Заявленное число — жёсткий предел.
            if total is not None and got >= total:
                break
            time.sleep(0.15)
        return used, total, got

    @staticmethod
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
        if _blocked(html):
            self.last_error = "hh показывает капчу"
            raise RuntimeError("hh.ru: капча вместо выдачи")
        return total_from(html)

    def _by_dates(self, base, seen, items, max_pages, budget, on_progress=None):
        """Режет запрос по датам публикации: текст и фильтры те же, окна не
        пересекаются. Нужно, когда даже разрез по профессии больше 2000."""
        used = 0
        # ширину окна считаем по фактической плотности: меряем последние сутки
        today = datetime.now(timezone.utc).date() + timedelta(days=1)
        daily = self._count({**base,
                             "date_from": self._fmt_day(today - timedelta(days=1)),
                             "date_to": self._fmt_day(today)}) or 0
        window = max(1, min(30, 1500 // max(daily, 1)))
        cursor = datetime.now(timezone.utc).date() + timedelta(days=1)
        empty = 0
        for _ in range(120 // window + 2):
            if used >= budget:
                break
            start_day = cursor - timedelta(days=window)
            window_base = dict(base)
            window_base["date_from"] = self._fmt_day(start_day)
            # hh включает обе границы: иначе пограничный день качается дважды
            window_base["date_to"] = self._fmt_day(cursor - timedelta(days=1))
            u, window_total, got = self._pages(window_base, seen, items, max_pages,
                                               budget - used)
            used += u
            if on_progress:
                note = "%s—%s: +%d, всего %d" % (self._fmt_day(start_day),
                                                 self._fmt_day(cursor), got, len(items))
                if window_total and window_total > max_pages * 20:
                    note += " (окно больше потолка: %d)" % window_total
                on_progress(len(items), note)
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
        вакансий больше, режем запрос по датам публикации: текст и фильтры те же,
        окна не пересекаются. Разрез по профессиям не используем: для части
        профессий hh игнорирует текст и отдаёт всю профессию — по запросу
        «python» приезжали курьеры с «Доставкой еды».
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

        items = finalize(items, salary_from, exclude_no_salary, region and region.get("name"))
        declared = getattr(self, "declared_total", None)
        if on_progress:
            if declared and len(items) < declared:
                # hh показывает в выдаче одни и те же карточки на разных страницах,
                # поэтому «найдено N» больше реально доступного
                note = "собрано %d; hh заявляет %d (в выдаче есть повторы)" % (len(items), declared)
            else:
                note = "подходящих %d" % len(items)
            if getattr(self, "last_error", None):
                note += "; часть страниц не отдалась: %s" % self.last_error[:80]
            on_progress(len(items), note)

        for i, it in enumerate(items[:detail_limit]):
            try:
                detail = fetch(it["url"])
            except Exception:
                time.sleep(0.3)  # пауза важна и при ошибке, иначе ловим 403/429 пачкой
                continue
            if "account/captcha" in detail or "Подтвердите, что вы не робот" in detail:
                self.last_error = "hh показал капчу на страницах вакансий"
                break  # дальше долбить бессмысленно: получим только капчу
            dm = re.search(r'data-qa="vacancy-description"[^>]*>(.*?)</div>\s*</div>', detail, re.S)
            desc = strip_tags(dm.group(1)) if dm else ""
            it["description"] = desc[:4000]
            tree = HTMLParser(detail)
            skills = [node.text(strip=True) for node in tree.css('[data-qa="skills-element"]')]
            it["skills"] = list(dict.fromkeys(s for s in skills if s))[:20]
            dm_date = re.search(r'"datePosted"\s*:\s*"([^"]+)"', detail)
            if dm_date:
                it["published_at"] = dm_date.group(1)[:19]
            em = EMAIL_RE.search(desc)
            if em:
                it["email"] = em.group(0)
            if on_progress and i % 10 == 0:
                on_progress(len(items), "детали %d/%d" % (i + 1, min(detail_limit, len(items))))
            time.sleep(0.25)
        # после догрузки знаем дату и текст: выкидываем старьё и то, что попало
        # в выдачу случайно (hh подмешивает «похожие» вакансии)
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
        return fresh


def salary_from_block(block):
    cur = "RUB"
    cm = re.search(r'<data value="(RUB|USD|EUR|KZT|BYN|UZS|GEL|AMD|AZN|KGS|UAH|RSD|TRY)">',
                   block)
    if cm:
        cur = cm.group(1)
    else:
        start = block.find("<data value=")
        tail_text = strip_tags(block[start:start + 400]) if start > 0 else ""
        if "€" in tail_text or "EUR" in tail_text.upper():
            cur = "EUR"
        elif "$" in tail_text or "USD" in tail_text.upper():
            cur = "USD"
    nums = [int(n) for n in re.findall(r'<data value="(\d{3,})">', block)]
    if not nums:
        return None, None, None
    start = block.find("<data value=")
    near = strip_tags(block[start:start + 400]) if start > 0 else ""
    if re.search(r"(за|/|в)\s*час", near, re.I):
        return None, None, cur
    if len(nums) >= 2:
        return min(nums[0], nums[1]), max(nums[0], nums[1]), cur
    lead = strip_tags(block[max(0, start - 60):start])[-30:] if start > 0 else ""
    if "до" in lead.lower():
        return None, nums[0], cur
    return nums[0], None, cur


hh = Source("hh.ru", "https://hh.ru", sweep=True)
zarplata = Source("zarplata.ru", "https://zarplata.ru", sweep=False)
