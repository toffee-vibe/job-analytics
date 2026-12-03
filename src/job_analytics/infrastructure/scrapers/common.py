import html as htmllib
import re
import time

import httpx

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


_client = httpx.Client(
    follow_redirects=True,
    timeout=httpx.Timeout(25.0),
    headers={
        "User-Agent": UA,
        "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
        # hh.ru отвечает 406, если в Accept есть application/json
        "Accept": "text/html,application/xhtml+xml",
    },
)


def fetch(url, timeout=25, retries=2):
    """Один GET с повтором на сетевых сбоях: 429 и 5xx — не наш случай для ретрая
    без паузы, поэтому просто пробуем ещё раз."""
    last: Exception | None = None
    for attempt in range(retries):
        try:
            response = _client.get(url, timeout=timeout)
            response.raise_for_status()
            return response.text
        except httpx.HTTPError as exc:
            last = exc
            if attempt + 1 < retries:
                time.sleep(1.5)
    raise last  # type: ignore[misc]


def fetch_json(url, timeout=25):
    """Для API: многие сайты отвечают 406, если в Accept только html."""
    response = _client.get(url, timeout=timeout,
                           headers={"Accept": "application/json"})
    response.raise_for_status()
    return response.json()


def strip_tags(s):
    """Снимает теги. unescape до чистки: иначе escaped-теги остаются в тексте."""
    text = htmllib.unescape(s or "")
    if "<" in text and re.search(r"</?[a-z]", text):
        text = htmllib.unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def strip_tags_lines(s):
    """Как strip_tags, но сохраняет разбиение на строки — нужно для постов."""
    s = re.sub(r"(?i)</?(p|div|br|li|h[1-6])[^>]*>", "\n", s or "")
    s = re.sub(r"<[^>]+>", "", s)
    lines = [re.sub(r"[ \t\u00a0]+", " ", line).strip()
             for line in htmllib.unescape(s).splitlines()]
    return "\n".join(line for line in lines if line)


CURRENCY_MARKERS = (
    (("сум", "so'm", "so‘m", "soʻm", "uzs"), "UZS"),
    (("тенге", "тг", "₸", "kzt"), "KZT"),
    (("сом", "kgs"), "KGS"),
    (("лари", "₾", "gel"), "GEL"),
    (("драм", "֏", "amd"), "AMD"),
    (("манат", "₼", "azn"), "AZN"),
    (("грн", "₴", "uah"), "UAH"),
    (("бел. руб", "byn"), "BYN"),
    (("дин", "rsd"), "RSD"),
    (("₺", "лир", "try", "tl"), "TRY"),
    (("$", "usd", "долл"), "USD"),
    (("€", "eur", "евро"), "EUR"),
)

# для местных валют суммы в разы больше: 18 млн сум — нормальная зарплата
CURRENCY_CEILING = {"UZS": 500_000_000, "KZT": 100_000_000, "KGS": 50_000_000,
                    "AMD": 50_000_000, "AZN": 10_000_000, "GEL": 10_000_000}


SYMBOLS = ("$", "€", "₸", "₾", "₼", "֏", "₴", "₺")
FIRST_WORD = "a-zа-яё"


def detect_currency(text):
    """Валюта по целому слову или символу: «Сумма» — не сумы, «title» — не лиры."""
    lowered = text.lower()
    for markers, code in CURRENCY_MARKERS:
        for marker in markers:
            if marker in SYMBOLS:
                if marker in lowered:
                    return code
                continue
            # падежи: «в сумах», «тенге», «лиры» — но не «сумма»
            pattern = (rf"(?<![{FIRST_WORD}]){re.escape(marker)}"
                       rf"(?:ах|ам|ами|ов|ы|и|е|у)?(?![{FIRST_WORD}])")
            if re.search(pattern, lowered):
                return code
    return "RUB"


def parse_salary(text):
    """'от 150 000 до 250 000 руб.' -> (150000, 250000, 'RUB')."""
    if not text:
        return None, None, None
    t = htmllib.unescape(text).replace("\xa0", " ").replace("\u2009", " ").replace("\u202f", " ")
    # 215К -> 215 000: множитель применяем ко всему числу, а не к последней цифре
    t = re.sub(r"(\d[\d\s]*?)\s*[КкKk]\b",
               lambda m: str(int(m.group(1).replace(" ", "")) * 1000), t)
    cur = detect_currency(t)
    ceiling = CURRENCY_CEILING.get(cur, 10_000_000)
    # телефон вырезаем до разбора: иначе его цифры попадут в зарплату
    t = re.sub(r"\+\d[\d\s\-()]{8,}", " ", t)
    nums = [int(n.replace(" ", "")) for n in re.findall(r"\d[\d ]{2,}", t)]
    # 1900–2100 — это годы, а не зарплаты; слишком большие числа тоже мусор
    nums = [n for n in nums if 1000 <= n <= ceiling and not 1900 <= n <= 2100]
    if not nums:
        return None, None, None
    # «до вычета налогов» — это не верхняя граница
    cleaned = re.sub(r"до\s+(вычета|налогообложения|налог\w*|3\s*лет|\d+\s*лет)",
                     " ", t, flags=re.I)
    anchors = list(re.finditer(r"(?P<word>от|до)?\s*(?P<number>\d[\d\s]{2,})", cleaned,
                               re.IGNORECASE))
    lo = hi = None
    if len(nums) >= 2:
        lo, hi = nums[0], nums[1]  # «150 000 – 250 000» без «от/до» — тоже вилка
    elif nums:
        prefix = ""
        for match in anchors:
            if int(match.group("number").replace(" ", "")) == nums[0]:
                prefix = (match.group("word") or "").lower()
                break
        if prefix == "до":
            hi = nums[0]
        else:
            lo = nums[0]
    if lo and hi and hi < lo:
        lo, hi = hi, lo
    # почасовые и дневные ставки не сравнимы с месячными окладами — считаем,
    # что зарплата не указана, иначе статистика уезжает
    if re.search(r"(/|за|в)\s*(час|день|смену)", t, re.I):
        return None, None, cur
    return lo, hi, cur


def parse_salary_intl(text):
    """Зарплата в местном формате: '70.000 - 90.000 RSD', '45.000 ₺'.
    Ищем только рядом с валютой, иначе в числа попадают даты и id."""
    if not text:
        return None, None, None
    t = htmllib.unescape(text).replace("\xa0", " ")
    marker = re.search(r"RSD|din\.?|EUR|€|₺|TL\b|TRY", t, re.I)
    if not marker:
        return None, None, None
    window = t[max(0, marker.start() - 45):marker.start()]
    nums = []
    for raw in re.findall(r"\d[\d.,\s]{2,}", window):
        cleaned = raw.strip().replace(" ", "").replace(",", "").replace(".", "")
        if cleaned.isdigit() and len(cleaned) >= 4:
            nums.append(int(cleaned))
    if not nums:
        return None, None, None
    token = marker.group(0).upper()
    if token.startswith("RSD") or token.startswith("DIN"):
        cur = "RSD"
    elif token.startswith("EUR") or token == "€":
        cur = "EUR"
    else:
        cur = "TRY"
    if len(nums) >= 2:
        return min(nums[0], nums[1]), max(nums[0], nums[1]), cur
    return nums[0], None, cur


def email_in(text):
    m = EMAIL_RE.search(text or "")
    return m.group(0) if m else None


MAX_AGE_DAYS = 120


def is_fresh(iso, days=MAX_AGE_DAYS):
    """Вакансии старше N дней в анализ не пускаем: попадаются объявления 2021 года."""
    if not iso:
        return True
    try:
        from datetime import datetime, timezone
        s = str(iso).replace("Z", "+00:00")
        if len(s) == 10:
            s += "T00:00:00+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - dt).days <= days
    except Exception:
        return True


def item_old(it):
    return not is_fresh(it.get("published_at"))


def finalize(items, salary_from=None, exclude_no_salary=False, region_name=None):
    out = []
    seen = set()
    for it in items:
        url = it.get("url")
        if not url or url in seen:
            continue
        seen.add(url)
        lo, hi = it.get("salary_min"), it.get("salary_max")
        if exclude_no_salary and not (lo or hi):
            continue
        # зарплатный порог здесь не применяем: числа ещё в разных валютах и
        # периодах, сравнивать их с рублями нельзя. Это делает анализ после
        # конвертации в рубли.
        if item_old(it):
            continue
        if region_name:
            reg = (it.get("region") or "").lower()
            if reg and region_name.lower() not in reg:
                continue
        out.append(it)
    return out
