"""What a film states, and what is on record to support it (production/SOURCES.md).

These rules find missing, contradicting and unchecked evidence. They compare words and numbers. They cannot tell whether a source
is right, whether it was understood, or whether a statement is true: that stays the work of the reviewer, and the report says so.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from core import manifest as mf
from core import units
from core.paths import ROOT
from core.tools import write_json

SOURCES_STUB = """# Sources

Facts: undecided

<!-- Does the film state anything about the real world that could be wrong, spoken or on screen? Set the line above to yes or no.
     no:  add  Reason: <fictional story | personal opinion | advertisement without claims | test | no words>
          Figures that belong to the story:  Invented: <segment ids>
     yes: look the facts up first, then account for every narration segment, in the table or in the line "No claim:".
          Segment  the narration segment ids, or  screen  for a statement that is only shown
          Source   a web address, a DOI, an ISBN, "calculation: ...", "file: <path>" or "supplied by the user"
          Checked  opened <date>   you opened the page or document and read the passage
                   supplied        the user gave it; nobody looked it up
                   abstract only   you read a summary and not the document itself (say so; the summary has to carry the claim)
                   search only     you saw it in search results and did not open it (this does not count as checked)
                   calculation | file
          What the source says     its own statement, including every "not", "usually" and number. Never adapt it to the script.
     Not sure?  Add a line   Uncertain: <segment ids> - <what is not known>   It stays visible until somebody else has judged it.
     Is a finding of the checker wrong?   Checker is wrong: <segment ids> - <why>   Also visible, and it needs a second pair of eyes.
     Does the checker ask whether a sentence and its source mean the same? Read both again. If they do:
          Read both: <segment id> - <source from the table> - "<the words of the source that settle it>" - <why it means the same>
     Check the request too: its premise may be wrong. -->

| Segment | Claim | Source | Checked | What the source says |
| --- | --- | --- | --- | --- |

No claim:
"""

# ---------------------------------------------------------------- language
WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)?")
NEGATION = re.compile(r"\b(?:not|no|never|none|nobody|nothing|neither|nor|without|cannot|hardly|rarely|seldom|\w+n['’]t|false|myth|wrong|untrue"
                      r"|nicht|kein\w*|nie|niemals|niemand|ohne|kaum|selten|falsch)\b", re.I)
CLASSES = {
    "all": re.compile(r"\b(?:always|every(?:one|body|thing|where)?|all|each|entirely|completely|immer|alle[rsmn]?|jede[rsmn]?|sämtliche)\b", re.I),
    "none": re.compile(r"\b(?:never|none|nobody|no one|nothing|impossible|nie|niemals|niemand|unmöglich|kein\w*)\b", re.I),
    "certain": re.compile(r"\b(?:guaranteed|proven|undeniabl[ey]|garantiert|bewiesen)\b", re.I),
    "superlative": re.compile(r"\b(?:the (?:very )?(?:first|only|best|worst)|(?:fast|slow|larg|bigg|small|old|new|strong|heav|light|high|deep|long|short|hott?|cold)i?est"
                              r"|first(?: \w+){0,3} (?:ever|in (?:history|the world))|(?:der|die|das) (?:erste|einzige|beste|größte|schnellste|kleinste)\w*)\b", re.I),
}
# Words from the lists above that say nothing absolute in these phrases
IDIOM = re.compile(r"\b(?:first of all|at first|above all|after all|at all|all (?:right|set|in one|you need|of (?:this|that|these))|that['’]?s all|once and for all"
                   r"|each (?:other|half|side|end|one)|not only|no (?:longer|matter|wonder|problem)|never ?mind|best (?:wishes|of luck)"
                   r"|the (?:very )?first (?:step|thing|rule|part|scene|stage|time|half|one|example|question|point|reason|way|phase|minute|second|day|week|look)s?)\b", re.I)
HEDGE = re.compile(r"\b(?:usually|often|most(?:ly)?|many|some(?:times)?|can|could|may|might|about|around|approximately|roughly|nearly|almost|tends?|typically|generally|likely|in most cases"
                   r"|meist(?:ens)?|oft|viele|manche|manchmal|kann|können|etwa|ungefähr|fast|in der regel)\b", re.I)
SCIENCE = re.compile(r"\b(?:scientists?|researchers?|(?:study|studies|research|evidence|data|experiments?) (?:shows?|proves?|suggests?|finds?|found|showed)|scientifically|clinically|according to"
                     r"|wissenschaftler\w*|forscher\w*|studien? (?:zeig\w*|beweis\w*)|laut (?:einer )?studie)\b", re.I)
EXPLAINS = re.compile(r"\b(?:explains?|explain(?:er|ing)|why|how (?:do|does|did|is|are|to)|facts?|science|history|tutorial|teach(?:es)?|lesson"
                      r"|erklär\w*|warum|wieso|wie (?:funktioniert|geht)|fakten|geschichte (?:der|des|von))\b", re.I)
FICTION = re.compile(r"\b(?:fiction\w*|story|tale|fairy|joke|comedy|sketch|invented|geschichte|märchen|erfunden\w*|witz)\b", re.I)
PERSONAL = re.compile(r"\b(?:i|i['’]\w+|me|my|mine|we|us|our|you|your|yours|ich|mich|mir|mein\w*|wir|uns|unser\w*|du|dich|dir|dein\w*|ihr|euch|euer|eure\w*)\b", re.I)
IMPERATIVE = re.compile(r"^(?:please |now |so |then |and |never |always |don['’]t |do not )*(?:follow|subscribe|share|comment|like|try|use|make|take|look|watch|click|visit|start|stop|ask|tell|save|check|keep|get|go|come|let|see|think|imagine|remember|wait|join|send|write|open|add)\b", re.I)
GENERIC = re.compile(r"^(?:most |many |some )?(?:\w+ )?\w+s (?:are|have|can|cannot|need|contain|cause|make|live|move)\b", re.I)
LOADED = re.compile(r"^(?:so |but |and )*(?:why|how come|how (?:do|does|can)|warum|wieso|weshalb)\b", re.I)  # "Why does X always ...?" states that X always does
OPPOSITE = [set(p.split()) for p in ("more less", "more fewer", "increases decreases", "increase decrease", "rises falls", "rise fall", "rising falling", "faster slower",
                                     "hotter colder", "warmer cooler", "higher lower", "larger smaller", "bigger smaller", "longer shorter", "heavier lighter", "before after",
                                     "clockwise counterclockwise", "expands contracts", "expand contract", "attracts repels", "attract repel", "gains loses", "gain lose",
                                     "stronger weaker", "above below", "toward away", "absorbs emits", "mehr weniger", "schneller langsamer", "steigt sinkt", "steigt fällt",
                                     "größer kleiner", "höher niedriger", "wärmer kälter")]
STOP = set("a an the of to in on at by for from with and or but so is are was were be been being it its this that these those as than then there here which who what when how why "
           "do does did has have had can could will would may might must just really very also into out up down over about not no never always every all each only usually often most "
           "der die das ein eine einer eines einem einen und oder aber so ist sind war waren es sich als dann hier dort wie was wer wenn im in am an auf mit von zu bei für nicht kein "
           "immer nie alle jede jeder jedes meist oft auch".split())
SMALL = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
SMALL |= {w: (i + 2) * 10 for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
SMALL |= {w: i + 1 for i, w in enumerate("eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf".split())}
SMALL |= {"half": 0.5}
SCALE = {"hundred": 100, "hundert": 100, "thousand": 1e3, "tausend": 1e3, "million": 1e6, "millionen": 1e6, "billion": 1e9, "milliarde": 1e9, "milliarden": 1e9}
NUMBER = re.compile(rf"(?P<n>\d[\d.,]*\d|\d|\b(?:{'|'.join([*SMALL, *SCALE])})\b(?:[ -](?:{'|'.join([*SMALL, *SCALE])})\b)*)(?P<s>(?:[ -](?:{'|'.join(SCALE)})\b)*)\s*-?(?P<u>{units.UNIT}(?!\w))?", re.I)


def norm(s: str) -> str:
    return re.sub(r"[^\w]+", " ", s.casefold()).strip()


def sentences(t: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?…;])\s+|(?<=[.!?…;][\"”“’'»)])\s+|\n+", t) if s.strip()]


# "No number is given": a remark about the source, not a denial of what it says
REMARK = re.compile(r"\bno (?:(?:exact|further|other|such) )?(?:number|figure|count|amount|date|year|value|details?|source|author)s?\b[^.;]*\b(?:given|stated|mentioned|named|noted|recorded|listed)\b", re.I)


def _stem(w: str) -> str:
    w = re.sub(r"['’]s$", "", w.casefold()).replace("our", "or")
    for end in ("ingly", "edly", "ing", "ies", "ied", "ed", "es", "s", "e"):
        if w.endswith(end) and len(w) - len(end) >= 3:
            return w[:-len(end)] + ("y" if end in ("ies", "ied") else "")
    return w


def content(t: str) -> set[str]:
    return {_stem(w) for w in WORD.findall(t) if w.casefold() not in STOP and len(w) > 1}


def absolute(t: str) -> list[tuple[str, str]]:
    """[(class, word)] of the absolute claims in a sentence. Sequencing words such as "First, do this" are not absolute."""
    plain = IDIOM.sub(" ", t)
    return [(k, m.group(0)) for k, rx in CLASSES.items() if (m := rx.search(plain))]


def _limited(sentence: str, word: str) -> bool:
    """Is the absolute word itself denied or weakened: "not all", "do not always", "almost never"?"""
    m = re.search(rf"\b{re.escape(word)}\b", sentence, re.I)
    if not m:
        return False
    before = " ".join(sentence[:m.start()].split()[-3:])
    return bool(re.search(r"(?:\b(?:not|nor|hardly|almost|nearly|nicht|fast|kaum)|n['’]t)(?: \w+)?\s*$", before, re.I))


def numbers(t: str, units_only=True) -> list[tuple[float, str, str]]:
    """[(value, unit, text)]. With units_only: figures that can be wrong. "One prompt" and "step 2" are not figures."""
    res, plain, end = [], [], 0
    for m in NUMBER.finditer(t):
        raw, unit = m.group("n").casefold(), m.group("u") or ""
        if unit and not units.is_unit(unit, raw, m.start("u") == m.end("s")):
            unit = ""
        if re.fullmatch(r"1\d{3}|20\d\d", raw) and not m.group("s") and re.search(r"\b(?:in|by|since|until|from|before|after|im|seit|bis|ab|vor|nach)\s*$", t[:m.start()], re.I) and unit.casefold() in ("people", "menschen", "personen"):
            unit = ""  # "In 1969 people landed": a year
        unit = unit.casefold()
        if raw[0].isdigit():
            v = raw.rstrip(".,")
            v = v.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", v) else v.replace(".", "") if re.fullmatch(r"\d{1,3}(\.\d{3}){2,}", v) else v.replace(",", ".")
            try:
                val = float(v)
            except ValueError:
                continue
            words = m.group("s").split()
        else:
            val, words = 0.0, []
            cur = 0.0
            for w in re.split(r"[ -]", raw):
                if w in SMALL:
                    cur += SMALL[w]
                else:
                    cur = (cur or 1) * SCALE[w]
                    if SCALE[w] >= 1000:
                        val, cur = val + cur, 0.0
            val += cur
            words = m.group("s").split()
        for w in words:
            val *= SCALE.get(w.casefold(), 1)
        if unit and res and not res[-1][1] and re.fullmatch(r"\s*(?:to|and|or|-|–|—|bis|und|oder)\s*", t[end:m.start()], re.I):  # "12 to 15 km"
            res[-1] = (res[-1][0], unit, f"{res[-1][2]} {unit}")
        end = m.end()
        big = any(k in (raw + m.group("s")).casefold() for k in SCALE)
        res.append((val, unit, m.group(0).strip()))
        plain.append(not (unit or big or (raw[0].isdigit() and 1000 <= val <= 2100 and val == int(val))))
    return [x for x, p in zip(res, plain) if not units_only or not p or x[1]]


LOOSE = re.compile(r"\b(?:about|around|almost|nearly|roughly|approximately|over|more than|under|less than|up to|etwa|rund|fast|über|knapp|ungefähr)\b", re.I)
LINKS = re.compile(r"https?://\S+|\b10\.\d{4,}/\S+|\bISBN\S*[\d -]*", re.I)  # digits in an address are no evidence


def figure(val: float, unit: str, sentence: str, where: str) -> tuple[str, str]:
    """Is this figure on record?  ("ok" | "judge" | "no", why). Units are converted; the same number with another kind of unit is not the same figure."""
    loose = bool(LOOSE.search(sentence))
    year = not unit and val == int(val) and 1000 <= val <= 2100
    tol = (10 / val if loose else 0) if year else 0.12 if loose else 0.02
    topic = content(NUMBER.sub(" ", sentence))
    best, seen = {}, {}
    for e in sentences(LINKS.sub(" ", where)):
        near = len(topic & content(NUMBER.sub(" ", e)))
        for v, u, text in numbers(e, units_only=False):
            how = units.compare(val, unit, v, u, tol)
            if how == "unclear" and not u and unit in ("times", "×", "mal") and re.search(re.escape(text) + r"(?!\s*\w)", e):
                how = "same"  # a ratio has no unit: "about 5.86" supports "almost six times"
            if how not in best or near > best[how]:
                best[how], seen[how] = near, (text, e)
    if "same" in best:
        if best.get("different", -1) > best["same"]:  # another sentence is closer to the topic and gives another figure of the same kind
            text, e = seen["different"]
            if unit and units.parse(unit) and units.parse(numbers(e, units_only=False)[0][1]):
                return "judge", f'the notes give this figure for something else, and "{text}" in the sentence that fits better: "{e[:80]}"'
        return "ok", ""
    if "unclear" in best:
        return "judge", f'the notes say "{seen["unclear"][0]}"; whether that is the same quantity is not clear'
    if (other := seen.get("different")) and unit and any(v == val for v, _, _ in numbers(other[1], units_only=False)):
        return "no", f'the notes say "{other[0]}"'
    if (other := seen.get("other kind")) and any(abs(v - val) <= tol * abs(val) for v, _, _ in numbers(other[1], units_only=False)):
        return "no", f'the notes say "{other[0]}", which is another kind of quantity'
    return "no", ""


PASSIVE = re.compile(r"\b(?:by|von|durch|wurden?|worden)\b", re.I)
PART = re.compile(r"\b(?:because|since|when|while|if|so|therefore|as|where|which|who|that|weil|wenn|während|sodass)\b", re.I)


def swapped(claim: str, e: str) -> bool:
    """The same words, with the two sides exchanged and nothing that could explain it, such as "by": "A beat B" and "B beat A"."""
    def parts(t):
        return [c for c in re.split(r"[,;:]", t) if len(content(c)) >= 3 and not PART.search(c.strip()) and not PASSIVE.search(c)]
    return any(len(content(a) & content(b)) >= 0.8 * len(content(a) | content(b)) and reordered(a, b) for a in parts(claim) for b in parts(e))


def reordered(claim: str, evidence: str) -> str | None:
    """A sentence of the evidence that has the same words around the same word, but the other way round: "A beat B" and "B beat A".
    Such sentences can mean the opposite or the same (passive voice). The program does not try to tell; it asks for a reviewer."""
    def order(t):
        return list(dict.fromkeys(_stem(w) for w in WORD.findall(NUMBER.sub(" ", t)) if w.casefold() not in STOP and len(w) > 1))
    a = order(claim)
    for e in sentences(evidence):
        b = order(e)
        both = [w for w in a if w in b]
        at = {w: b.index(w) for w in both}
        if any(at[x] > at[mid] > at[y] for i, x in enumerate(both) for j, mid in enumerate(both[i + 1:], i + 1) for y in both[j + 1:]):
            return e
    return None


def contradiction(claim: str, evidence: str) -> str | None:
    """A sentence of the evidence that says the opposite of the claim in nearly the same words. None does not mean "supported"."""
    want = content(claim)
    if len(want) < 2:
        return None
    best, hit = 0.0, []
    for s in sentences(evidence):
        share = len(want & content(s)) / len(want)
        if share >= 0.6 and share >= best - 0.01:
            hit = ([] if share > best + 0.01 else hit) + [s]
            best = max(best, share)
    if not hit:
        return None
    def side(m):  # "..., where there is no vacuum": something the claim adds, not a denial of the sentence it is compared with
        thing = content(" ".join(claim[m.end():].split()[:2]))
        return re.search(r"\bwhere there (?:is|are|was|were)\s*$", claim[:m.start()], re.I) and thing and not any(thing & content(s) for s in hit)
    neg = sum(not side(m) for m in NEGATION.finditer(claim)) % 2
    words = {w.casefold() for w in WORD.findall(claim)}

    def against(s):
        if any(_limited(s, w) for _, w in absolute(s)):  # "not all", "not always": denies a flat statement, agrees with "usually"
            return not HEDGE.search(claim)
        there = {w.casefold() for w in WORD.findall(s)}
        flipped = any(len(p & words) == 1 and len(p & there) == 1 and p & words != p & there for p in OPPOSITE)
        return (len(NEGATION.findall(REMARK.sub(" ", s))) % 2 != neg) != flipped
    return hit[0] if all(against(s) for s in hit) else None


def support(said: str, claim: str, evidence: str, source: str = "") -> list[str]:
    """Reasons why this evidence does not carry what the film says."""
    res = []
    for s in sentences(said):
        if s.endswith("?") and not (LOADED.search(s) and absolute(s)):
            continue
        topic = content(s) | content(claim)
        if (c := contradiction(s, evidence)):
            res.append(f'the noted evidence denies or limits this: "{c[:90]}"')
            continue
        for kind, word in absolute(s):
            if _limited(s, word):
                continue
            ok, against = False, None
            for e in sentences(evidence):
                same = CLASSES[kind].search(IDIOM.sub(" ", e))
                limited = [w for _, w in absolute(e) if _limited(e, w)]
                if limited and topic & content(e):
                    against = e
                elif same and topic & content(e) and not (kind == "all" and NEGATION.search(e) and not absolute(s)[0][0] == "none"):
                    ok = True
            if against:
                res.append(f'it says "{word}", but the noted evidence limits that: "{against[:90]}"')
            elif not ok:
                res.append(f'it says "{word}", but the noted source does not')
        for val, unit, text in numbers(s):
            how, why = figure(val, unit, s, f"{evidence}\n{source}")
            if how == "no":
                res.append(f'the figure "{text}" is not in the noted evidence' + (f"; {why}" if why else ""))
    return list(dict.fromkeys(res))


def doubts(said: str, claim: str, evidence: str, source: str = "") -> list[tuple[str, str]]:
    """What the program cannot settle and somebody has to read: [(why, kind)].
    kind  reversed   the two sides are exchanged; the creator cannot settle that alone, and there is no export
          ambiguous  a hint that may well be wrong; the creator may settle it with a "Read both:" line
          no match   nothing could be compared; the creator decides"""
    res, notes = [], sentences(evidence)
    for s in sentences(said):
        if s.endswith("?"):
            continue
        for val, unit, text in numbers(s):
            how, why = figure(val, unit, s, f"{evidence}\n{source}")
            if how == "judge":
                res.append((f'the figure "{text}": {why}', "ambiguous"))
        if turned := reordered(s, evidence):
            flat = swapped(s, turned)
            res.append((f'the notes {"say it the other way round" if flat else "use the same words in another order, so who does what may be reversed"}: "{turned[:90]}"', "reversed" if flat else "ambiguous"))
    if notes and content(said) and not content(NUMBER.sub(" ", f"{said} {claim}")) & content(evidence):
        res.append(("the sentence and the notes share no word, so the program could not compare them", "no match"))
    return list(dict.fromkeys(res))


# ---------------------------------------------------------------- the file
SOURCE = re.compile(r"https?://[\w.-]+\.\w+|\b10\.\d{4,}/\S+|\bISBN\b|\bcalculation:\s*\S+|\bsupplied by the user\b", re.I)
FILE_SOURCE = re.compile(r"\bfile:\s*([^|;]+)", re.I)
CHECKED = {"summary only": re.compile(r"\b(?:abstract|summary|summaries|overview|preview|first page)s?\b[^.;]{0,20}\bonly\b|\bonly (?:the |its |an? )?(?:abstract|summary|overview|preview|first page)\b|^(?:abstract|summary)\b", re.I),
           "opened": re.compile(r"^(?:opened|read|inspected)\b.*\d{4}-\d\d-\d\d", re.I), "supplied": re.compile(r"^supplied\b", re.I),
           "search only": re.compile(r"^(?:search|not opened|snippet)", re.I), "calculation": re.compile(r"^calculat", re.I), "file": re.compile(r"^file\b", re.I)}


ADDRESS = re.compile(r"https?://[^\s|<>\"')\]]+", re.I)
DOI = re.compile(r"\b(10\.\d{4,}(?:\.\d+)*/[^\s|<>\"'?#]+)", re.I)
TRACKING = re.compile(r"^(?:utm_\w+|gclid|fbclid|msclkid|mc_[ce]id|ref|ref_src|source|share|si)$", re.I)


def documents(cell: str) -> dict[str, str]:
    """{document: as written} of one source cell. Two addresses of the same document are one document: http or https, www, a mark within the page,
    tracking, and a DOI written in any way. Whether two different addresses hold the same text cannot be seen here, so they stay two."""
    res, rest = {}, cell
    for m in ADDRESS.finditer(cell):
        raw = m.group(0).rstrip(".,;:")
        u = urlsplit(raw)
        if d := DOI.search(u.path):
            key = "doi:" + re.sub(r"/(?:full|pdf|abstract|epdf|html)$|\.pdf$", "", d.group(1).rstrip(".,;:/").lower())
        else:
            query = "&".join(sorted(q for q in u.query.split("&") if q and not TRACKING.match(q.partition("=")[0])))
            key = re.sub(r"^www\.", "", (u.hostname or "").lower()) + re.sub(r"/(?:index\.html?)?$", "", u.path) + (f"?{query}" if query else "")
        res.setdefault(key, raw)
        rest = rest.replace(m.group(0), " ")
    for m in DOI.finditer(rest):
        res.setdefault("doi:" + m.group(1).rstrip(".,;:/").lower(), m.group(1))
    for m in re.finditer(r"\bISBN[\s:-]*([\dxX][\dxX -]{8,16})", rest, re.I):
        res.setdefault("isbn:" + re.sub(r"\D", "", m.group(1)), m.group(0).strip())
    for m in FILE_SOURCE.finditer(rest):
        res.setdefault("file:" + m.group(1).strip(" `"), m.group(0).strip())
    if m := re.search(r"\bcalculation:\s*(.+)", rest, re.I):
        res.setdefault("calculation:" + norm(m.group(1)), m.group(0).strip())
    if re.search(r"\bsupplied by the user\b", rest, re.I):
        res.setdefault("supplied by the user", "supplied by the user")
    return res


def _ids(s: str) -> list[str]:
    return [i for i in re.split(r"[,\s]+", s) if i]


def _state(source: str, checked: str) -> str:
    """How far a source was checked, according to the creator's own note."""
    for k, rx in CHECKED.items():
        if rx.search(checked.strip()):
            return k
    if re.search(r"https?://|\b10\.\d{4,}/|ISBN", source, re.I):
        return "not recorded"
    return "file" if FILE_SOURCE.search(source) else "calculation" if re.search(r"calculation:", source, re.I) else "supplied" if re.search(r"supplied by the user", source, re.I) else "not recorded"


def read(proj: Path) -> dict:
    """SOURCES.md as data. Tables of earlier versions, without the column "Checked", stay readable."""
    f = proj / "production" / "SOURCES.md"
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(SOURCES_STUB, encoding="utf-8")
    text = re.sub(r"<!--.*?-->", "", f.read_text(encoding="utf-8-sig"), flags=re.S)

    def line(name):
        return [m.strip() for m in re.findall(rf"^\W*{name}:[ \t]*(.*)$", text, re.I | re.M)]

    def noted(name):
        res = {}
        for ln in line(name):
            ids, _, why = ln.partition(" - ")
            res.update({i: why.strip() for i in _ids(ids)})
        return res
    facts = re.search(r"^\W*Facts:\s*(yes|no)\b", text, re.I | re.M)
    rows = []
    for ln in text.splitlines():
        if ln.strip().startswith("|"):
            r = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", ln.strip().strip("|"))]
            if len(r) >= 4 and r[0].lower() != "segment" and not set(r[0]) <= set("-: "):
                src, chk, says = (r[2], r[3], r[4]) if len(r) >= 5 else (r[2], "", r[3])
                rows.append({"ids": _ids(r[0]), "claim": r[1], "source": src, "state": _state(src, chk), "says": says})
    return {"facts": facts and facts.group(1).lower(), "reason": (line("Reason") or [""])[0], "rows": rows,
            "free": {i for ln in line("No claim") for i in _ids(ln)}, "invented": {i for ln in line("Invented") for i in _ids(ln)},
            "read_both": {i: (*rest.partition(" - ")[::2],) for ln in line("Read both") for ids, _, rest in [ln.partition(" - ")] for i in _ids(ids)},
            "uncertain": noted("Uncertain"), "override": noted("Checker is wrong"), "changed": noted("Evidence changed"),
            "screen_free": {norm(x) for ln in line("Screen, no claim") for x in ln.split(";") if x.strip()}}


def _p(text: str, fix: str, scene: str = "", at=None, level="stop", basis="missing evidence", **more) -> dict:
    """basis: contradiction | unsupported | missing evidence | ambiguous | settled by the creator | declared. It keeps a wrong film apart from a cautious program."""
    return {"kind": "sources", "scene": scene, "at": at, "problem": text, "fix": fix, "level": level, "basis": basis, **more}


def settled(d: dict, i: str, rows: list[dict]) -> tuple[bool, str]:
    """Does a "Read both:" line settle an ambiguous hint? It has to point at a source of this segment and quote what is on record there."""
    if i not in d["read_both"]:
        return False, ""
    source, rest = d["read_both"][i]
    quote = re.search(r"[\"“„»«](.+?)[\"”“»«](?:\s*-\s*|\s+)(.*)$", rest)
    mine = [r for r in rows if source.strip() and norm(source) in norm(r["source"])]
    if not mine:
        return False, "it does not name a source of this segment"
    if not quote or len(quote.group(1).split()) < 3 or not any(norm(quote.group(1)) in norm(r["says"]) for r in mine):
        return False, "it does not quote words that the table records for that source"
    if len(WORD.findall(quote.group(2))) < 5:
        return False, "it does not explain why both mean the same"
    if not any(r["state"] in ("opened", "supplied", "calculation", "file") for r in mine):
        return False, "that source was not opened"
    return True, quote.group(2).strip()


def _doubt(d: dict, i: str, rows: list[dict], text: str, why: str, kind: str, at=(None,)) -> dict:
    """A hint of doubts() as a finding: settled, open, or a suspected reversal."""
    if kind == "no match":
        return _p(f"{text}: {why}", "read both, and correct the script if they do not mean the same", *at, level="judge", basis="ambiguous", own=True)
    if kind == "reversed":
        return _p(f"{text}: {why}", "correct the sentence, so that both say who does what in the same way. Only somebody who did not write it can decide otherwise", *at, level="judge", basis="contradiction")
    ok, note = settled(d, i, rows)
    if ok:
        return _p(f'{text}: {why}. The creator read both: "{note}"', "nothing to do; an independent reviewer sees this", *at, level="note", basis="settled by the creator")
    return _p(f"{text}: {why}" + (f' (the line "Read both: {i}" does not count: {note})' if note else ""),
              f'read both. If they do not mean the same, correct the script. If they do, add to SOURCES.md:  Read both: {i} - <source> - "<its words>" - <why it means the same>', *at, level="judge", basis="ambiguous", labelled=True)


def _source_ok(proj: Path, cell: str) -> bool:
    if m := FILE_SOURCE.search(cell):
        name = m.group(1).strip(" `")
        return bool(name) and any((d / name).is_file() for d in (proj, ROOT))
    return bool(SOURCE.search(cell))


def _claims_something(s: str, fiction: bool) -> str | None:
    """Why a sentence that is declared free of claims looks like a claim."""
    if s.endswith("?"):
        a = absolute(s) if LOADED.search(s) and not fiction and not PERSONAL.search(s) else None
        return f'takes something absolute for granted ("{a[0][1]}")' if a else None
    if m := SCIENCE.search(s):
        return f'refers to research ("{m.group(0)}")'
    figs = [x for x in numbers(s) if x[1]] if not fiction else [x for x in numbers(s) if x[1] in ("%", "percent", "prozent", "×", "km", "kg", "km/h", "mph")]
    if figs:
        return f'gives a figure ("{figs[0][2]}")'
    if fiction or PERSONAL.search(s) or IMPERATIVE.search(s):
        return None
    if a := absolute(s):
        return f'states something absolute ("{a[0][1]}")'
    return "states a general fact" if GENERIC.search(s) else None


def _planned(proj: Path) -> str | None:
    from core import director
    return director.risk_of(proj)


def check(proj: Path, segs: list[dict], keep_history=True) -> list[dict]:
    """Findings about the sources of the narration. level "stop" keeps the film from being finished; "judge" needs a decision by a reviewer."""
    how = "the comment in the file explains the format"
    d, man = read(proj), mf.load(proj)
    said = {str(s.get("id")): s.get("text", "") for s in segs}
    if not d["facts"]:
        return [_p('production/SOURCES.md does not say "Facts: yes" or "Facts: no"', f"decide whether the film states facts ({how})")]
    res: list[dict] = []
    if d["facts"] == "no":
        if len(d["reason"]) < 6:
            res.append(_p('"Facts: no" needs a line "Reason: ..."', "say why nothing in the film can be factually wrong"))
        if (word := EXPLAINS.search(man.get("prompt") or "")) or man.get("template") == "explainer":
            why = f'the request says "{word.group(0)}"' if word else "it uses the explainer template"
            res.append(_p(f'"Facts: no" does not fit: {why}', "set Facts: yes and list the sources"))
        elif (planned := _planned(proj)) in ("factual", "technical"):
            res.append(_p(f'"Facts: no" does not fit: the plan calls the film {planned}', 'set Facts: yes and list the sources; or, if the film really states nothing, plan again with a lower risk and the reason'))
        fiction = bool(FICTION.search(d["reason"]))
        for i, t in said.items():
            for s in sentences(t):
                if i not in d["invented"] and (why := _claims_something(s, fiction)):
                    res.append(_p(f'"Facts: no", but the narration {why}: "{s[:70]}"', "set Facts: yes and give its source"
                                  + (f"; or, if the story invents it:  Invented: {i}" if fiction else ""), i))
        return res
    if not d["rows"]:
        return [_p("Facts: yes, but no source is listed", f"add a table row for each claim ({how})")]
    done, bad = set(), set()
    for r in d["rows"]:
        label, c = ", ".join(r["ids"]), r["claim"][:60]
        if said and (unknown := [i for i in r["ids"] if i not in said and i != "screen"]):
            res.append(_p(f"SOURCES.md names segments that the narration does not have: {', '.join(unknown)}", "use the current segment ids"))
        if not _source_ok(proj, r["source"]):
            res.append(_p(f'no usable source for "{c}"', 'give a web address, DOI, ISBN, "calculation: ...", "file: ..." or "supplied by the user"', label))
        elif r["state"] in ("search only", "not recorded"):
            doubt = all(i in d["uncertain"] for i in r["ids"])
            what = "was only seen in search results" if r["state"] == "search only" else "does not say how it was checked"
            res.append(_p(f'the source for "{c}" {what}', 'open it, read the passage and write "opened <date>"; or find another source; or leave the claim out',
                          label, level="judge" if doubt else "stop"))
        elif r["state"] == "summary only":
            res.append(_p(f'for "{c}" only a summary was read, not the document', "open the document if you can; or make sure that the summary itself says it, with its limits", label, level="judge", basis="missing evidence", own=True))
        elif r["state"] == "supplied":
            res.append(_p(f'"{c}" comes from the user and was not looked up', "say so to the user when you deliver; check it if it is easy to check", label, level="note", basis="declared"))
        if len(r["says"]) < 12:
            res.append(_p(f'"{c}" does not record what the source says', "write down the sentence or number that supports the claim", label))
        elif (opp := contradiction(r["claim"], r["says"])):
            res.append(_p(f'"{c}" and its noted evidence say the opposite: "{opp[:80]}"', "correct the claim and the script", label, basis="contradiction"))
            bad |= set(r["ids"])
        done |= set(r["ids"])
    for i, t in said.items():
        mine = [r for r in d["rows"] if i in r["ids"]]
        if mine:
            found = support(t, " ".join(r["claim"] for r in mine), "\n".join(r["says"] for r in mine), " ".join(r["source"] for r in mine))
            for why in found:
                own = d["override"].get(i)
                res.append(_p(f'"{t[:70]}": {why}' + (f' (the creator objects: "{own}")' if own else ""),
                              'say what the source says, for example "usually" or "most"; do not change the evidence to fit the script', i, level="judge" if own else "stop",
                              basis="contradiction" if "denies or limits" in why or "evidence limits" in why else "unsupported"))
                bad.add(i)
            for why, kind in doubts(t, " ".join(r["claim"] for r in mine), "\n".join(r["says"] for r in mine), " ".join(r["source"] for r in mine)):
                res.append(_doubt(d, i, mine, f'"{t[:70]}"', why, kind, (i,)))
        elif i not in d["free"]:
            res.append(_p(f'not covered: "{t[:70]}"', 'add a table row, or list the segment after "No claim:"', i))
        else:
            res += [_p(f'listed under "No claim:", but it {why}: "{s[:70]}"', "add a table row with its source", i)
                    for s in sentences(t) if (why := _claims_something(s, False))]
    for i, why in d["uncertain"].items():
        res.append(_p(f"uncertain ({i}): {why or 'no explanation given'}", "somebody other than the creator decides whether the film may say this" if why else "say what is not known",
                      i, level="judge" if why else "stop"))
    for i, why in d["override"].items():
        if not why:
            res.append(_p(f'"Checker is wrong: {i}" gives no reason', "write the reason after a hyphen", i))
    return res + _history(proj, d, said, bad, keep_history)


def _history(proj: Path, d: dict, said: dict, bad: set, keep: bool) -> list[dict]:
    """Evidence that changed after the checker refused it, while the script stayed the same, is suspicious. It is shown until it is explained and judged."""
    f = proj / "production" / "evidence.json"
    try:
        old = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        old = {"segments": {}, "changes": []}
    now, changes = {}, old["changes"]
    for i, t in said.items():
        ev = [[r["source"], r["says"]] for r in d["rows"] if i in r["ids"]]
        now[i] = {"said": t, "evidence": ev, "refused": i in bad}
        was = old["segments"].get(i)
        if was and was["refused"] and was["said"] == t and was["evidence"] != ev:
            changes.append({"segment": i, "at": mf.now(), "said": t, "before": was["evidence"], "after": ev})
        elif was and was["said"] != t:
            changes = [c for c in changes if c["segment"] != i]  # the script was corrected
    changes = [c for c in changes if c["segment"] in said]
    if keep and {"segments": now, "changes": changes} != old:
        write_json(f, {"segments": now, "changes": changes})
    res = []
    for i in dict.fromkeys(c["segment"] for c in changes):
        why = d["changed"].get(i)
        res.append(_p(f'the evidence for "{said[i][:60]}" was changed after the checker refused it' + (f': "{why}"' if why else ""),
                      "correct the script instead; or explain the change with a line  Evidence changed: <segment> - <why>", i, level="judge" if why else "stop"))
    return res


# ---------------------------------------------------------------- statements on screen
def screen(proj: Path, texts: list[dict], segs: list[dict]) -> list[dict]:
    """Figures and statements that are shown, not spoken. Captions repeat the narration, so they are left out."""
    d = read(proj)
    if not d["facts"]:
        return []
    fiction = d["facts"] == "no" and bool(FICTION.search(d["reason"]))
    spoken = " ".join(s.get("text", "") for s in segs)
    record = "\n".join([spoken, *(f"{r['claim']}\n{r['says']}\n{r['source']}" for r in d["rows"])])
    known, res = content(record), []
    for t in texts:
        s, at = t["text"], (t["scene"], t["at"])
        if t["scene"] == "captions" or norm(s) in d["screen_free"] or s.endswith("?"):
            continue
        if d["facts"] == "no":
            if "screen" not in d["invented"] and (why := _claims_something(s, fiction)):
                res.append(_p(f'"Facts: no", but the text on screen {why}: "{s[:70]}"', "set Facts: yes and give its source", *at))
            continue
        rows = [r for r in d["rows"] if "screen" in r["ids"] and (norm(s) in norm(r["claim"]) or norm(r["claim"]) in norm(s) or len(content(s) & content(r["claim"])) >= max(1, 0.6 * len(content(s))))]
        if rows:
            for why in support(s, " ".join(r["claim"] for r in rows), "\n".join(r["says"] for r in rows), " ".join(r["source"] for r in rows)):
                res.append(_p(f'on screen "{s[:70]}": {why}', "show what the source says", *at))
            for why, kind in doubts(s, " ".join(r["claim"] for r in rows), "\n".join(r["says"] for r in rows), " ".join(r["source"] for r in rows)):
                res.append(_doubt(d, "screen", rows, f'on screen "{s[:70]}"', why, kind, at))
            continue
        fix = 'add a row with the segment  screen ; or, if it claims nothing:  Screen, no claim: <text>; <text>'
        for val, unit, text in numbers(s):
            how, why = figure(val, unit, s, record)
            if how != "ok":
                res.append(_p(f'on screen "{s[:70]}": the figure "{text}" ' + (why if how == "judge" else "is neither spoken nor in the sources" + (f"; {why}" if why else "")), fix, *at,
                              level="judge" if how == "judge" else "stop"))
        a = absolute(s)
        if a and not PERSONAL.search(s) and not any(k == kk and content(s) & content(o) for o in sentences(record) for k, _ in a for kk, _ in absolute(o)):
            res.append(_p(f'on screen "{s[:70]}": "{a[0][1]}" is neither spoken nor in the sources', fix, *at))
        elif len(content(s)) >= 3 and len(content(s) & known) < 0.5 * len(content(s)):
            res.append({**_p(f'"{s[:70]}" is only on screen, and no source mentions it', fix, *at, level="judge"), "own": True})
    return res


def coverage(proj: Path, segs: list[dict]) -> dict:
    """Numbers for the report. A row of the table is a claim with its source, not a source of its own: one page that supports six claims is one document.
    "opened" is what the creator wrote down. Nobody watched it, so it is reported as a note and never as proof."""
    d, said = read(proj), {str(s.get("id")) for s in segs}
    docs: dict[str, dict] = {}
    rows: dict[str, int] = {}
    addresses = set()
    for r in d["rows"]:
        rows[r["state"]] = rows.get(r["state"], 0) + 1
        for key, raw in documents(r["source"]).items():
            x = docs.setdefault(key, {"document": key, "as_written": raw, "states": [], "claims": []})
            x["claims"].append({"segments": r["ids"], "claim": r["claim"], "checked": r["state"]})
            if r["state"] not in x["states"]:
                x["states"].append(r["state"])
            if raw.lower().startswith("http"):
                addresses.add(raw.partition("#")[0])

    def rank(x):  # the best that is on record for any of its claims
        return next((s for s in ("opened", "file", "calculation", "supplied", "summary only", "search only") if s in x["states"]), "not recorded")
    found = check(proj, segs, keep_history=False) if d["facts"] == "yes" else []
    unsupported = sorted({i for p in found if p["level"] == "stop" and p["basis"] in ("unsupported", "contradiction") for i in _ids(p["scene"]) if i in said}
                         | {i for i in said if d["facts"] == "yes" and i not in d["free"] and not any(i in r["ids"] for r in d["rows"])})
    best: dict[str, int] = {}
    for x in docs.values():
        best[rank(x)] = best.get(rank(x), 0) + 1
    return {"facts": d["facts"], "claims": len(d["rows"]), "claims_by_check": rows, "documents": len(docs), "documents_by_check": best, "addresses": len(addresses), "list": list(docs.values()),
            "read_both": len(d["read_both"]), "segments": len(segs), "segments_with_evidence": len({i for r in d["rows"] for i in r["ids"]} & said), "unsupported": unsupported,
            "uncertain": len(d["uncertain"]), "overrides": len(d["override"])}


def in_words(cov: dict) -> str:
    """The coverage as one sentence for a report."""
    def parts(x):
        return ", ".join(f"{n} {'opened by the creator (own note)' if k == 'opened' else k}" for k, n in x.items()) or "none"
    return (f"{cov['segments_with_evidence']} of {cov['segments']} narration segments have evidence; {cov['claims']} claims on record rest on {cov['documents']} different document(s), {cov['addresses']} web address(es): {parts(cov['documents_by_check'])}. "
            f"Per claim: {parts(cov['claims_by_check'])}. Without support: {', '.join(cov['unsupported']) or 'none'}. {cov['uncertain']} uncertain, {cov['overrides']} objections to the checker")
