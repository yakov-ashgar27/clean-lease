# מגיש: יעקב אשגר
"""טעינת החוק וחיתוכו לקטעים (chunking) בשלוש שיטות, כדי שאפשר יהיה להשוות ביניהן."""
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

LAW_FILE = Path(__file__).resolve().parent.parent / "corpus" / "law.txt"
SOURCE_URL = "https://he.wikisource.org/wiki/חוק_השכירות_והשאילה"


@dataclass
class Section:
    id: str
    title: str
    group: str
    body: str

    @property
    def label(self):
        return self.id if self.id.startswith("תוספת") else f"סעיף {self.id}"


@dataclass
class Chunk:
    id: str
    text: str                      # הטקסט שמוצג ומצוטט
    index_text: str                # הטקסט שנכנס לאינדקס (כולל כותרת הסעיף כהקשר)
    sections: tuple                # אילו סעיפים הקטע מכסה (לצורך שיפוט רלוונטיות)
    title: str = ""
    group: str = ""
    meta: dict = field(default_factory=dict)

    @property
    def section(self):
        return self.sections[0]


@lru_cache
def sections() -> tuple[Section, ...]:
    out = []
    for block in re.split(r"^@@", LAW_FILE.read_text("utf-8"), flags=re.M)[1:]:
        head, body = block.split("\n", 1)
        sid, title, group = head.split("|")
        out.append(Section(sid, title, group, body.strip()))
    return tuple(out)


@lru_cache
def section_map() -> dict[str, Section]:
    return {s.id: s for s in sections()}


@lru_cache
def other_laws() -> dict[str, Chunk]:
    """סעיפים בודדים מחוקים אחרים. הם נכנסים לאינדקס של המערכת (by_structure_all), והסוכן יכול גם לקרוא אותם ישירות דרך read_section."""
    out = {}
    for block in LAW_FILE.with_name("other_laws.txt").read_text("utf-8").split("@@")[1:]:
        head, body = block.split("\n", 1)
        sid, title, url = head.split("|")
        out[sid] = Chunk(sid, body.strip(), body.strip(), (sid,), title, meta={"url": url})
    return out


@lru_cache
def plain() -> dict[str, str]:
    lines = LAW_FILE.with_name("plain.txt").read_text("utf-8").splitlines()
    return dict(x.split(": ", 1) for x in lines if x and x[0] != "#")


ADMIN = re.compile(r" או על סכום אחר שקבע שר המשפטים.*?הסכום המעודכן| ?\((?:5|8)\) (?:חוזה שכירות למגורים מסוג אחר|פרטים נוספים) שקבע שר המשפטים[^;()]*|,? כהגדרתו בחוק [^;]*?–\d{4},?")


def indexed(line: str) -> str:
    """מה שנכנס לאינדקס: בלי סמכויות של השר ומנגנון העדכון, שמאריכים את הקטע ולא עוזרים לשוכר. הציטוט המוצג תמיד מלא."""
    return ADMIN.sub("", line)


def by_structure() -> list[Chunk]:
    """קטע לכל סעיף קטן, עם כותרת הסעיף כהקשר."""
    out = []
    for s in sections():
        for line in s.body.split("\n"):
            m = re.match(r"\(([א-ת])\) ", line)
            cid = f"{s.id}({m.group(1)})" if m else s.id
            out.append(Chunk(cid, line, f"{s.title}. {indexed(line)}", (s.id,), s.title, s.group))
    return out


def by_structure_plain() -> list[Chunk]:
    """כמו by_structure, ובנוסף הרחבת מסמך: תיאור יומיומי של הסעיף נכנס לאינדקס. זו השיטה שהמערכת משתמשת בה."""
    for c in (out := by_structure()):
        c.index_text += " " + plain().get(c.section, "")
    return out


def by_structure_all() -> list[Chunk]:
    """המאגר של המערכת: חוק השכירות, ובנוסף סעיפים בודדים מחוקים אחרים שנוגעים לשכירות."""
    others = [Chunk(c.id, c.text, f"{c.title}. {c.text} {plain().get(c.id, '')}", c.sections, c.title, "חוק אחר", c.meta) for c in other_laws().values()]
    return by_structure_plain() + others


def by_section() -> list[Chunk]:
    return [Chunk(s.id, s.body, f"{s.title}. {s.body}", (s.id,), s.title, s.group) for s in sections()]


def by_fixed(size: int = 60, overlap: int = 15) -> list[Chunk]:
    """חלון קבוע של מילים, בלי להתחשב במבנה החוק (קו בסיס להשוואה)."""
    words = [(w, s.id) for s in sections() for w in f"{s.title}. {s.body}".split()]
    out = []
    for i in range(0, len(words), size - overlap):
        win = words[i:i + size]
        text = " ".join(w for w, _ in win)
        count = {}
        for _, sid in win:
            count[sid] = count.get(sid, 0) + 1
        covered = tuple(sorted(count, key=lambda k: -count[k]))
        out.append(Chunk(f"חלון {len(out) + 1}", text, text, covered))
        if i + size >= len(words):
            break
    return out


CHUNKERS = {"all": by_structure_all, "expanded": by_structure_plain, "structure": by_structure, "section": by_section, "fixed": by_fixed}
