# מגיש: יעקב אשגר
"""הסוכן. לכל סעיף בחוזה: מנסח שאילתה → מאחזר מהחוק → בודק אם הראיות מספיקות ואם לא מנסח מחדש →
מחליט איזה כלי להפעיל → מנסח ממצא. בסוף, סוכן מבקר בודק כל ממצא מול המקור לפני שהוא מוצג."""
import re
from datetime import date

from . import llm
from .classify import TOPICS, absent, topics_of
from .checks import CHECKS, GENERAL, Finding, base, non_waivable, days_in
from .contract import Clause, as_chunks, canonical, extract_facts, split_clauses
from .corpus import by_structure, other_laws, section_map
from .doctype import inspect
from .feedback import adjust
from .mcp_server import ToolBox
from .retrieval import Retriever
from .text import normalize
from .summary import summarize

BY_LLM = "מודל שפה"
LAW = {c.id: c for c in by_structure()} | other_laws()
TOP_K = 10           # סעיפים שאוחזרו שמפעילים בדיקות. כל בדיקה עוד מאמתת את עצמה, ולכן עומק נוסף לא יוצר אזעקות
MIN_EVIDENCE = 0.16           # כיסוי מינימלי של מונחי השאילתה; מתחתיו מאחזרים שוב עם משוב
MAX_CLAUSES = 80
BOILER = re.compile(r"^(?:(?:חוזה|הסכם) שכירות|שנערך ונחתם|ו?הואיל|לפיכך|ו?לראיה|חתימ|_{4,}|בין:)")


class Context:
    def __init__(self, clauses, facts, tools, today):
        self.clauses = [Clause(c.id, c.label, canonical(c.text)) for c in clauses]
        self.facts, self.tools, self.today = facts, tools, today
        self.log = []

    async def call(self, name, **args):
        out = await self.tools.call(name, **args)
        self.log.append({"type": "tool", "tool": name, "args": args, "result": out})
        return out


def boiler(c):
    """סעיף פתיחה או חתימה, שאין בו התחייבות."""
    return bool(BOILER.search(c.text) and len(c.text) < 400 and not re.search(r"ישלם|רשאי|מתחייב", c.text))


def applicability(f):
    """סעיף 25טו: האם ההגנות של שכירות למגורים חלות בכלל על החוזה."""
    if f.special:
        return False, f"נראה שמדובר ב{f.special}. לפי סעיף 25טו ההגנות המיוחדות לשכירות למגורים אינן חלות."
    if f.relative:
        return False, "החוזה הוא בין קרובי משפחה. לפי סעיף 25טו(ב) מותר לצדדים להתנות על רוב ההגנות."
    if f.months and f.months <= 3 and not (f.option_tenant or f.option_landlord):
        return False, "תקופה של עד שלושה חודשים בלי אופציה. לפי סעיף 25טו(א)(2) ההגנות המיוחדות אינן חלות."
    if f.months and f.months > 120:
        return False, "תקופה של יותר מעשר שנים. ייתכן שלפי סעיף 25טו(א)(3) ההגנות המיוחדות אינן חלות."
    if f.rent and f.rent > 20000:
        return False, "שכר הדירה גבוה מ־20,000 ₪. ייתכן שלפי סעיף 25טו(א)(4) ההגנות אינן חלות. יש לבדוק את התקרה המעודכנת לשנה זו."
    return True, "ההגנות של שכירות למגורים (סימן ו׳) חלות על החוזה."


def critic(f: Finding, evidence: set, applies: bool, reason: str, clause_text: str, facts=None) -> Finding:
    """המבקר לא סומך על מי שכתב את הממצא: הוא בודק שהמקור קיים, שאוחזר, שהציטוט מילה במילה ושהחישוב נכון."""
    chunk = LAW.get(f.section)
    if not chunk:
        f.critic.append("הסעיף שצוטט לא קיים במאגר")
        return f
    if chunk.section not in evidence:
        f.critic.append("הסעיף לא נמצא בראיות שאוחזרו")
        return f
    if f.quote and normalize(f.quote) not in normalize(chunk.text):
        f.critic.append("הציטוט לא תאם לנוסח החוק והוחלף במקור")
        f.quote = ""
    f.quote = f.quote or chunk.text
    c = f.calc
    if "cap" in c and round(min(c["third_of_period"], c["three_months"])) != c["cap"]:
        f.critic.append("החישוב לא התאמת")
        return f
    if f.by == BY_LLM:
        if f.section == "25י(ב)" and facts and facts.rent and facts.months:      # תקרת הערובות היא חישוב, ולא עניין לשיקול דעת של מודל
            total, cap = sum(d["amount"] for d in facts.deposits), min(facts.rent * facts.months / 3, facts.rent * 3)
            if total <= cap + 1:
                f.critic.append(f"לפי החישוב הערובות הכרוכות בהוצאה כספית הן {total:,.0f} ₪, והתקרה היא {cap:,.0f} ₪. שטר חוב וערב אישי לא נספרים")
                return f
        if f.section == "25י(ה)" and 0 < max(days_in(clause_text), default=0) <= 60:
            f.critic.append("המועד שבחוזה הוא עד 60 ימים, כמו בחוק")
            return f
        if f.level != "info":
            f.level = "info"
            f.critic.append("רק מודל השפה מצא את זה ואין כלל שמאמת, ולכן זו הערה לבדיקה ולא ממצא")
    if f.level == "void" and not non_waivable(f.section):
        f.level = "attention"
        f.critic.append("הסעיף ניתן להתניה, ולכן זו המלצה ולא הפרה")
    if f.level == "void" and not applies and " לחוק" not in f.section:
        f.level = "attention"
        f.critic.append("ההגנות אינן חלות על החוזה הזה: " + reason)
    f.confirmed = True
    return f


def completeness(clauses, f):
    """בדיקה מול התוספת השנייה: מה חסר בחוזה."""
    t = " ".join(c.text for c in clauses)
    miss = []
    if not re.search(r"רחוב|רח'|שד'|שדרות|ברח|דירה מס|כתובת", t):
        miss.append("כתובת הדירה")
    if len(re.findall(r"ת\.?\s?ז|תעודת זהות|ת\"ז", t)) < 2:
        miss.append("מספרי זהות של שני הצדדים")
    if not f.months:
        miss.append("תקופת השכירות")
    if not f.rent:
        miss.append("דמי השכירות")
    if not re.search(r"(?:פג[םמ]|ליקו\w+)[^.]{0,60}(?:ידוע|גילה|פירט|להלן|הבאים|קיימים)|(?:ידוע|מצהיר)[^.]{0,80}(?:פג[םמ]|ליקו)", t):
        miss.append("פירוט פגמים שידועים למשכיר")
    if not re.search(r"ריהוט|מרוהט|ציוד|אבזרים|אביזרים|תכולה|מזגן|מטבח|חדרים", t):
        miss.append("תיאור הדירה והציוד שבה")
    return miss


async def deadlines(ctx):
    f, out = ctx.facts, []
    if not f.end:
        return out
    plan = []
    if f.start:
        plan.append((f.start.isoformat(), "תחילת השכירות", "לבדוק את הדירה, לצלם ולרשום ליקויים", None))
    if f.option_landlord:
        plan.append((None, "מועד אחרון להודעת המשכיר על הארכה", "סעיף 25יב(ב): 90 ימים לפני תום התקופה", 90))
    if f.option_tenant:
        plan.append((None, "מועד אחרון להודיע על מימוש האופציה", "סעיף 25יב(ג): 60 ימים לפני תום התקופה", 60))
    plan.append((f.end.isoformat(), "סיום השכירות והחזרת הדירה", "למסור את הדירה פנויה ולתעד את מצבה", None))
    plan.append((None, "מועד אחרון להחזרת הערובה", "סעיף 25י(ה): 60 ימים מהשבת הדירה, אם אין חובות", -60))
    for day, title, note, before in plan:
        if before is not None:
            day = (await ctx.call("days_before", day=f.end.isoformat(), days=before))["date"]
        info = await ctx.call("date_info", day=day)
        act = info.get("act_by", day)
        if act != day and before and before > 0:
            note += f". התאריך נופל ב{info.get('closed') or 'סוף שבוע'}, ולכן כדאי להודיע עד {'.'.join(reversed(act.split('-')))}"
        out.append({"date": day, "act_by": act if before and before > 0 else day, "title": title, "note": note})
    return sorted(out, key=lambda x: x["date"])


async def analyze(text: str, today: date | None = None, mode: str = "full", use_critic: bool = True, brain=None, force: bool = False):
    """גנרטור של אירועים, כדי שהאפליקציה תציג את מהלך הסוכן בזמן אמת."""
    doc = inspect(text)
    if not doc["lease"] and not force:                            # עוצרים לפני האחזור ולפני מודל השפה
        yield {"type": "error", "code": "not_lease", "message": doc["message"]}
        return
    clauses = split_clauses(text)[:MAX_CLAUSES]
    if len(clauses) < 2 or sum(len(c.text) for c in clauses) < 120:
        yield {"type": "error", "message": "לא מצאתי כאן חוזה. נסו קובץ אחר או תמונה ברורה יותר."}
        return
    facts = extract_facts([Clause(c.id, c.label, canonical(c.text)) for c in clauses])
    applies, reason = applicability(facts)
    if not doc["lease"]:
        applies, reason = False, "המסמך לא זוהה כחוזה שכירות ונבדק לבקשתכם. אין להסתמך על התוצאה, גם אם לא נמצאו בה בעיות."
    brain = brain if brain is not None else llm.from_env()
    yield {"type": "start", "clauses": [c.__dict__ for c in clauses], "facts": facts.as_dict(), "applies": applies, "reason": reason, "lease": doc["lease"],
           "brain": brain.name if brain else "כללים בלבד"}
    findings, evidence_by_clause = [], {}
    async with ToolBox() as tools:
        ctx = Context(clauses, facts, tools, today or date.today())
        for c in ctx.clauses:
            if boiler(c):
                yield {"type": "skip", "clause": c.id, "why": "סעיף פתיחה, אין צורך באחזור"}
                continue
            ctx.log = []
            hits = await _retrieve(ctx, c, mode)
            ev = {h["section"] for h in hits["hits"]}
            evidence_by_clause[c.id] = ev
            found = await _check(ctx, c, [h["section"] for h in hits["hits"]], ev)
            yield {"type": "clause", "clause": c.id, "steps": ctx.log, "found": len(found)}
            findings += found
        if brain:
            async for ev in llm.review(brain, ctx, clauses, facts, findings, evidence_by_clause):
                yield ev
        n = len(findings)
        by_id = {c.id: c.text for c in clauses}
        if use_critic:
            findings = [critic(f, evidence_by_clause.get(f.clause, set()), applies, reason, by_id.get(f.clause, ""), facts) for f in findings]
            dropped = [f for f in findings if not f.confirmed]
            findings = [f for f in findings if f.confirmed]
            yield {"type": "critic", "checked": n, "dropped": [{"title": f.title, "why": f.critic} for f in dropped],
                   "changed": sum(bool(f.critic) for f in findings)}
        ctx.log = []
        dl = await deadlines(ctx)
        yield {"type": "deadlines", "steps": ctx.log, "items": dl}
        order = {"void": 0, "attention": 1, "info": 2}
        findings.sort(key=lambda f: (order[f.level], f.clause))
        miss = completeness(clauses, facts)
        topics = topics_of(clauses, boiler)
        yield {"type": "done", "findings": [f.__dict__ for f in findings], "missing": miss, "deadlines": dl, "summary": summarize(clauses, facts, findings, miss, dl, BY_LLM),
               "message": letter(findings, clauses), "tool_calls": len(tools.calls), "topics": {k: TOPICS[v] for k, v in topics.items() if v != "gen"}, "absent": absent(clauses, topics)}


async def _check(ctx, c, sections, evidence):
    """מפעיל את הבדיקות של הסעיפים שאוחזרו, ואז את הבדיקות הכלליות. בדיקה כללית שמצאה משהו קוראת את סעיף החוק שלה לפני שהיא מדווחת."""
    found = [f for check in {k: 0 for s in sections for k in CHECKS.get(s, ())} for f in await check(ctx, c)]
    for check in GENERAL:
        for f in await check(ctx, c):
            if (await ctx.call("read_section", section=base(f.section)))["ok"]:
                evidence.add(base(f.section))
                found.append(f)
    return found


async def _retrieve(ctx, c: Clause, mode="full"):
    if mode != "full":                    # לצורך הניסוי: אותו סוכן עם מנוע אחזור חלש יותר
        from .tools import search_clause
        r = search_clause(c.text, TOP_K, mode=mode)
        ctx.log.append({"type": "tool", "tool": "search_law", "args": {"query": c.text}, "result": r})
        return r
    r = await ctx.call("search_law", query=c.text, k=TOP_K, clause=True)
    cov = max((h["coverage"] for h in r["hits"]), default=0)
    if cov < MIN_EVIDENCE:
        ctx.log.append({"type": "think", "text": f"הראיות חלשות (כיסוי {cov:.0%}). מרחיב את השאילתה במשוב רלוונטיות ומחפש שוב."})
        again = await ctx.call("search_law", query=c.text, k=TOP_K, feedback=True, clause=True)
        seen = {h["id"] for h in r["hits"]}
        r["hits"] += [h for h in again["hits"] if h["id"] not in seen]
    return r


def _cite(section):
    return f"סעיף {section}" if " לחוק" in section else f"סעיף {section} לחוק"


def letter(findings, clauses):
    bad = [f for f in findings if f.level != "info" and f.fix and f.by != BY_LLM]      # למשכיר שולחים רק מה שאומת בכללים
    if not bad:
        return ""
    lab = {c.id: c.label or str(c.id) for c in clauses}
    lines = ["שלום,", "", "תודה על החוזה. קראתי אותו, ואשמח לתקן כמה סעיפים לפני החתימה, כדי שיתאימו לחוק השכירות והשאילה ויהיו ברורים לשנינו:", ""]
    for i, f in enumerate(bad, 1):
        lines += [f"{i}. סעיף {lab[f.clause]}: {f.title} ({_cite(f.section)}).", f"   נוסח מוצע: {f.fix}"]
    return "\n".join(lines + ["", "אם נוח לך לדבר על זה, אני זמין. תודה!"])


async def ask(question: str, contract: str = "", brain=None, marks=()):
    """שאלה חופשית. הסוכן מחליט אם לחפש בחוק, בחוזה, או להפעיל כלי אחר."""
    brain = brain if brain is not None else llm.from_env()
    clauses = split_clauses(contract) if contract else []
    facts = extract_facts(clauses) if clauses else None
    async with ToolBox() as tools:
        ctx = Context(clauses, facts, tools, date.today())
        ctx.marks = list(marks)
        mine = Retriever(chunks=as_chunks(clauses)).search(question, k=3)["hits"] if len(clauses) > 1 else []
        verified = await _verified(ctx, mine)
        if brain:
            try:
                answer, cites = await llm.answer(brain, ctx, question, mine, facts, verified)
                return {"answer": answer, "sources": cites, "contract": mine, "steps": ctx.log, "brain": brain.name}
            except llm.LLMError as e:
                ctx.log.append({"type": "think", "text": f"המודל לא זמין ({e}). עובר למענה לפי מקורות בלבד."})
        extra = await _route(ctx, question)
        r = await ctx.call("search_law", query=question, k=4)
        r["hits"], note = adjust(question, r["hits"], ctx.marks, LAW)
        if note:
            ctx.log.append({"type": "think", "text": note})
        hits = [h for h in r["hits"] if h["score"] >= 0.45 and h["coverage"] > 0.05][:3]
        near = {h["section"] for h in r["hits"]}
        checked = [(k, f) for k, fs in verified.items() for f in fs if base(f.section) in near or " לחוק" in f.section]
        if checked and not extra:
            text = "\n".join(f"סעיף {k} בחוזה: {f.title} ({_cite(f.section)}). {f.why}" for k, f in checked[:2])
            hits = [{"id": f.section, "section": LAW[f.section].section, "title": LAW[f.section].title, "text": LAW[f.section].text} for _, f in checked[:2]]
        elif extra:
            sec = "25י(ב)" if re.search(r"פי?קדון|ערוב|ערבו", question) else "25יב(ג)" if "אופצי" in question else ""
            text, hits = "\n".join(extra), [{"id": sec, "section": LAW[sec].section, "title": LAW[sec].title, "text": LAW[sec].text}] if sec else []
        elif not hits:
            text = "לא מצאתי תשובה במקורות. נסו לנסח אחרת."
        else:
            text = f"הסעיף הרלוונטי ביותר הוא {hits[0]['section'] if " לחוק" in hits[0]['section'] else section_map()[hits[0]['section']].label}, {hits[0]['title']}. הנוסח מופיע למטה."
        return {"answer": text, "sources": hits, "contract": mine, "steps": ctx.log, "brain": "כללים בלבד"}


async def _verified(ctx, mine):
    """מריץ על סעיפי החוזה הקרובים לשאלה את אותן בדיקות כמו בבדיקת החוזה, כדי שהתשובה והדוח לא יסתרו זה את זה."""
    want, out, log = {h["id"] for h in mine}, {}, ctx.log
    applies, reason = applicability(ctx.facts) if ctx.facts else (True, "")
    for c in ctx.clauses:
        if f"חוזה {c.label or c.id}" not in want:
            continue
        ctx.log = []
        ev = {h["section"] for h in (await _retrieve(ctx, c))["hits"]}
        found = await _check(ctx, c, sorted(ev), ev)
        found = [f for f in (critic(f, ev, applies, reason, c.text) for f in found) if f.confirmed and f.level != "info"]
        if found:
            out[str(c.label or c.id)] = found
    ctx.log = log
    if out:
        ctx.log.append({"type": "think", "text": "בדיקת סעיפי החוזה הקשורים: " + "; ".join(f"סעיף {k}: {f.title} ({f.section})" for k, fs in out.items() for f in fs) + "."})
    return out


async def _route(ctx, q):
    """ניתוב בלי מודל שפה: מזהה אם השאלה דורשת חישוב או API."""
    q, f, out = normalize(q), ctx.facts, []
    nums = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]{2,}", q)]
    if re.search(r"מדד|הצמד|צמוד|התייקר", q):
        amount = next((n for n in nums if n < 1900 or n > 2100), f.rent if f else None)
        start = re.search(r"(20\d\d)", q)
        if amount and (start or (f and f.start)):
            frm = f"{start.group(1)}-01-01" if start else f.start.isoformat()
            if frm <= ctx.today.isoformat():
                r = await ctx.call("cpi_linkage", amount=amount, from_date=frm)
                out.append(f"{amount:,.0f} ₪ שהוצמדו למדד מ־{frm[:4]} הם היום {r['linked_amount']:,.0f} ₪ ({r['change_percent']}%)." if r["ok"] else r["error"] + ".")
    if f and f.rent and f.months and re.search(r"פי?קדון|ערוב|ערבו|ביטחון|בטחון", q):
        r = await ctx.call("guarantee_cap", monthly_rent=f.rent, months=f.months, requested=sum(d["amount"] for d in f.deposits))
        out.append(f"בחוזה שלך התקרה היא {r['cap']:,.0f} ₪" + (f", ונדרשו {r['requested']:,.0f} ₪." if r["requested"] else "."))
    if f and f.end and re.search(r"מתי|עד איזה תאריך|מועד", q) and re.search(r"אופצי|להאריך|להודיע|לחדש", q):
        d = (await ctx.call("days_before", day=f.end.isoformat(), days=60))["date"]
        i = await ctx.call("date_info", day=d)
        out.append(f"החוזה מסתיים ב־{f.end:%d.%m.%Y}. המועד האחרון להודיע על מימוש אופציה הוא {'.'.join(reversed(d.split('-')))}" +
                   (f", ובפועל כדאי עד {'.'.join(reversed(i['act_by'].split('-')))}." if i.get("act_by", d) != d else "."))
    return out
