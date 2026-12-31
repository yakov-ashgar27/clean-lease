# מגיש: יעקב אשגר
"""עיבוד טקסט בעברית: נרמול, פיצול למילים (tokenization), מילות עצירה וגזירה קלה (light stemming)."""
import re
import unicodedata

STOP = set("""של על את עם אל או אם כל לא כי גם רק אך זה זו זאת הוא היא הם הן אני אנחנו לו לה להם יש אין היה היתה יהיה תהיה
יהיו כך כן בין לפי ידי אשר שהוא שהיא להלן לעיל האמור כאמור בו בה ובין מן מה מי איך האם אז עד כמו יותר אותו אותה בכל לכל וכן
ולא ואת אולם ובלבד הזה הזאת לי שלי שלו שלה בעל יום""".split())
FINALS = str.maketrans("ךםןףץ", "כמנפצ")
SUFFIXES = ("ותיהמ", "יהמ", "ותיו", "ויות", "יות", "ימ", "ות", "יו", "יה", "תו", "תה", "ה", "ת", "ו")
WORD = re.compile(r"[א-ת]+(?:[\"״׳'][א-ת]+)*|[a-z]+|\d+(?:[.,]\d+)*")


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"[\u0591-\u05BD\u05BF-\u05C7]", "", s)            # ניקוד וטעמים
    s = re.sub(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", s)  # סימני כיווניות
    s = s.replace("־", " ").replace("–", "-").replace("—", "-")
    s = s.replace("״", '"').replace("”", '"').replace("“", '"').replace("׳", "'").replace("’", "'")
    return s


def stem(w: str) -> str:
    """מסיר תחיליות (ו,ה,ב,ל,מ,ש,כ) וסופיות נפוצות, כל עוד נשארות לפחות 3 אותיות."""
    if not ("א" <= w[0] <= "ת"):
        return w
    w = w.translate(FINALS)
    if w.startswith("ו") and len(w) > 3 and w[1] != "ו":
        w = w[1:]
    for p in ("מה", "שה", "כש", "לכש"):
        if w.startswith(p) and len(w) - len(p) >= 4:
            w = w[len(p):]
            break
    if w[0] in "הבלשכמ" and len(w) >= 5:
        w = w[1:]
    for s in SUFFIXES:
        if w.endswith(s) and len(w) - len(s) >= 3:
            return w[: -len(s)]
    return w


def grams(s: str, n: int = 3) -> list[str]:
    """תלת־אות: כל שלוש אותיות רצופות במילה, עם סימון תחילה וסוף. כך "מנעול" ו"מנעולים" חולקים רוב מונחים גם כשהגזירה מפספסת."""
    out = []
    for w in WORD.findall(normalize(s).lower()):
        w = w.replace('"', "").replace("'", "")
        if w not in STOP and len(w) > 1:
            w = f"_{w.translate(FINALS)}_"
            out += [w[i:i + n] for i in range(max(1, len(w) - n + 1))]
    return out


def tokens(s: str, stemming: bool = True, stop: bool = True) -> list[str]:
    out = []
    for w in WORD.findall(normalize(s).lower()):
        w = w.replace('"', "").replace("'", "")
        if stop and (w in STOP or (len(w) == 1 and not w.isdigit())):
            continue
        out.append(stem(w) if stemming else w)
    return out
