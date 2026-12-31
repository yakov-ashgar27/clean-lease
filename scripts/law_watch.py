# מגיש: יעקב אשגר
"""מעקב אחר שינויים בחוק: סורק (crawler) קטן שמתחיל מעמוד החוק בוויקיטקסט, מכבד robots.txt, ומשווה את הנוסח לזה שבמאגר.

גם מחוץ לעמוד הראשי: הוא עוקב אחרי הקישורים לחוקים אחרים שהמערכת מצטטת, ורושם את גרף הקישורים. לא מעדכן כלום לבד, רק מדווח.
הרצה: python scripts/law_watch.py   (רץ פעם בשבוע ב־GitHub Actions)
"""
import re
import sys
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cleanlease.corpus import SOURCE_URL, other_laws, sections
from cleanlease.text import normalize

AGENT = "clean-lease-law-watch/1.0 (+https://github.com/yakov-ashgar27/clean-lease)"
DELAY, MAX_PAGES = 2, 5


class Page(HTMLParser):
    """שולף טקסט וקישורים מ־HTML, בלי סקריפטים ועיצוב."""
    def __init__(self, base):
        super().__init__()
        self.base, self.text, self.links, self.skip = base, [], [], 0

    def handle_starttag(self, tag, attrs):
        self.skip += tag in ("script", "style")
        if tag == "a" and (href := dict(attrs).get("href")):
            self.links.append(unquote(urldefrag(urljoin(self.base, href))[0]))

    def handle_endtag(self, tag):
        self.skip -= tag in ("script", "style") and self.skip > 0

    def handle_data(self, d):
        if not self.skip:
            self.text.append(d)


def plain(s):
    return re.sub(r"[^א-ת0-9]+", "", normalize(s))


def crawl(start, wanted, get, allowed, delay=DELAY):
    """סריקה לרוחב: תור (frontier), רשימת עמודים שנראו, והשהיה בין בקשות."""
    queue, seen, out = [start], {start}, {}
    while queue and len(out) < MAX_PAGES:
        url = queue.pop(0)
        if not allowed(url):
            continue
        p = Page(url)
        p.feed(get(url))
        out[url] = p
        for link in p.links:
            if link not in seen and urlparse(link).netloc == urlparse(start).netloc and link in wanted:
                seen.add(link)
                queue.append(link)
        if queue:
            time.sleep(delay)
    return out


def changed(page_text):
    """משפטים מהמאגר שכבר לא מופיעים בעמוד. רשימות ממוספרות נבדקות פריט־פריט, כי המספור מוצג שם אחרת."""
    text, out = plain(page_text), []
    for s in sections():
        for part in re.split(r"\n|\([א-ת\d]+\)|[;:]", s.body):
            k = plain(part)
            if len(k) > 14 and k not in text:
                out.append(f"{s.id}: {part.strip()[:90]}")
    return out


def main():
    start = unquote(SOURCE_URL)
    robots = RobotFileParser()
    client = httpx.Client(headers={"User-Agent": AGENT}, timeout=30, follow_redirects=True)
    robots.parse(client.get(urljoin(start, "/robots.txt")).text.splitlines())
    wanted = {unquote(c.meta["url"]) for c in other_laws().values()}
    pages = crawl(start, wanted, lambda u: client.get(u).raise_for_status().text, lambda u: robots.can_fetch(AGENT, u))
    if start not in pages:
        print("robots.txt לא מתיר לקרוא את העמוד")
        return 0
    diff = changed(" ".join(pages[start].text))
    print(f"## מעקב חוק\n\nנסרקו {len(pages)} עמודים. {len(diff)} משפטים שונים מהנוסח שבמאגר.\n")
    print("\n".join(f"- לבדוק: {d}" for d in diff) or "אין שינוי.")
    for u, p in pages.items():
        print(f"\nקישורים מ־{urlparse(u).path.split('/')[-1]}: {len(p.links)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
