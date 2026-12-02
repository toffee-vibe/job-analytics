import re
import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch
from job_analytics.infrastructure.scrapers import serbia

html = fetch(serbia.BASE + "/oglasi-za-posao?" + urllib.parse.urlencode({"q": "python"}))
for pattern in (r'href="[^"]*(?:page|strana)[^"]*"', r'"total[A-Za-z]*"\s*:\s*\d+',
                r'"per_page"\s*:\s*\d+', r'/api/[a-z0-9/_-]+'):
    found = list(dict.fromkeys(re.findall(pattern, html)))[:6]
    print(pattern, "->", found)
