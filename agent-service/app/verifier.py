"""Checks a proposed requirement against the text of its source. No language model is involved."""
import re
import unicodedata
from datetime import date
from functools import lru_cache

from .schemas import Extraction

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
MONTHS = "january february march april may june july august september october november december".split()


@lru_cache(maxsize=512)
def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    s = re.sub(r"[\u2018\u2019\u201c\u201d\"'`]", "", s)
    s = re.sub(r"(?<=\d),(?=\d)", "", s)
    s = re.sub(r"[\u2010-\u2015-]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def in_words(n: int) -> str:
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (" " + ONES[n % 10] if n % 10 else "")
    if n < 1000:
        return ONES[n // 100] + " hundred" + (" " + in_words(n % 100) if n % 100 else "")
    return in_words(n // 1000) + " thousand" + (" " + in_words(n % 1000) if n % 1000 else "")


def has_number(text: str, value: float) -> bool:
    t = norm(text)
    forms = [f"{value:g}"]
    if float(value).is_integer() and 0 < value < 100000:
        w = in_words(int(value))
        forms += [str(int(value)), w, w.replace("hundred ", "hundred and ")]
    # "ten crore" must not match inside "ten thousand" or "one hundred ten"
    return any(re.search(rf"(?<![\w.]){re.escape(f)}(?!\.\d)(?!\w)(?! (?:hundred|thousand)\b)", t) for f in forms)


def has_quote(source: str, quote: str) -> bool:
    q = norm(quote)
    return len(q) >= 10 and q in norm(source)


def has_section(text: str, section: str) -> bool:
    t = norm(text)
    s = norm(section)
    if not re.match(r"\d", s):
        return s in t
    base = re.match(r"\d+[a-z]{0,2}", s).group()
    # the full reference first, e.g. 2(85) or "clause (85) of section 2"
    sub = re.findall(r"\((\w+)\)", s)
    if sub and re.search(rf"clause \({sub[0]}\) of section {base}\b", t):
        return True
    target = re.escape(s if sub else base)
    tail = r"(?!\w)"
    # "sections 28 30" is a range after hyphens are normalised
    if re.search(rf"(?:sections?|s\.|sec\.)\s*{target}{tail}", t):
        return True
    return bool(re.search(rf"\b(?:sections?)\s[\d(), and]*\b{target}{tail}", t))


def has_date(text: str, iso: str) -> bool:
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return False
    t = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", norm(text)).replace(",", "")
    m = MONTHS[d.month - 1]
    forms = [f"{d.day} {m} {d.year}", f"{m} {d.day} {d.year}", f"{d.day} {m[:3]} {d.year}", iso.replace("-", " "),
             f"{d.day:02}.{d.month:02}.{d.year}", f"{d.day:02} {d.month:02} {d.year}", f"{d.day:02}/{d.month:02}/{d.year}"]
    return any(f in t for f in forms)


def verify(x: Extraction, source_text: str) -> dict:
    """Returns the checks and a verdict. 'rejected' means the claim must not reach the user."""
    good = [q for q in x.quotes if has_quote(source_text, q)]
    problems = []
    if not good or len(good) < len(x.quotes):
        problems.append("A quoted passage is not in the source")
    section_ok = has_section(source_text, x.section)
    if not section_ok:
        problems.append(f"Section {x.section} is not mentioned in the source")
    numbers = sorted({float(c.value) for g in x.conditions or [] for c in g
                      if isinstance(c.value, (int, float)) and not isinstance(c.value, bool)
                      and not (c.field == "employees" and c.value == 1) and c.value != 0})
    missing = [n for n in numbers if not any(has_number(q, n) for q in good)]
    if missing:
        problems.append("Threshold not in the quoted text: " + ", ".join(f"{n:g}" for n in missing))
    date_ok = None
    if x.effective_date:
        date_ok = has_date(source_text, x.effective_date)
    return {"verdict": "rejected" if problems else "verified", "problems": problems, "section_found": section_ok,
            "thresholds_found": not missing, "date_found": date_ok, "good_quotes": good}
