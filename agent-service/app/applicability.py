"""Decides applicability by comparing profile values with verified thresholds. The language model has no say here."""
import operator
from .schemas import Condition

LABELS = {
    "effective_type": "Treated in law as", "company_type": "Company type", "industry": "Industry",
    "turnover_cr": "Turnover", "paid_up_capital_cr": "Paid-up capital", "net_worth_cr": "Net worth",
    "net_profit_cr": "Net profit", "borrowings_cr": "Borrowings", "deposits_cr": "Public deposits",
    "employees": "Employees", "workers": "Workers", "is_listed": "Listed on a stock exchange",
    "is_subsidiary": "Subsidiary company", "is_holding": "Holding company",
    "parent_is_public": "Parent is a public company", "uses_power": "Manufacturing uses power",
    "has_foreign_investment": "Foreign investment received or made overseas",
    "has_msme_dues_over_45_days": "Dues to micro or small suppliers over 45 days",
    "is_small_company": "Small company status",
}
FIELDS = set(LABELS)
MONEY = {f for f in FIELDS if f.endswith("_cr")}
OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt, "==": operator.eq, "!=": operator.ne}
OP_WORDS = {">=": "at least", ">": "more than", "<=": "up to", "<": "less than", "==": "", "!=": "not", "in": "one of"}


def derive(profile: dict) -> tuple[dict, list[str]]:
    """Adds facts that follow from the profile, and says which ones were assumed."""
    p, notes = dict(profile), []
    t = p.get("company_type")
    if t == "private" and p.get("is_subsidiary") is False:
        p["parent_is_public"] = False
    if t == "private":
        # Section 2(71): a private subsidiary of a public company is deemed public.
        parent = p.get("parent_is_public")
        p["effective_type"] = {True: "public", False: "private"}.get(parent) if parent is not None else None
        if parent is None:
            p["_type_note"] = True
            notes.append("It is not known whether the parent is a public company. If it is, section 2(71) treats this "
                         "company as public and the public company tests apply.")
    else:
        p["effective_type"] = t
    if p.get("is_listed") is None and t in ("private", "opc"):
        p["is_listed"] = False
        notes.append("Assumed not listed, because this is a private or one person company.")
    if p.get("industry"):
        p["industry"] = p["industry"].strip().lower()
    return p, notes


def check(c: Condition, p: dict) -> bool | None:
    v = p.get(c.field)
    if c.field == "workers" and v is None:
        # Workers are a subset of employees, so the head count is an upper limit only.
        top = p.get("employees")
        if top is not None and c.op in (">=", ">") and not OPS[c.op](top, c.value):
            return False
        return None
    if v is None:
        return None
    if c.op == "in":
        return v in c.value
    try:
        return OPS[c.op](v, c.value)
    except TypeError:
        return None


def evaluate(groups: list[list[Condition]], p: dict) -> tuple[bool | None, list[str], list[Condition]]:
    """Three-valued logic: true, false, or unknown with the fields that would settle it."""
    missing: list[str] = []
    results = []
    for g in groups:
        r = [(c, check(c, p)) for c in g]
        if all(v is True for _, v in r):
            return True, [], g
        if any(v is False for _, v in r):
            results.append(False)
        else:
            results.append(None)
            for c, v in r:
                if v is None:
                    missing += [f for f in ask_for(c.field, p) if f not in missing]
    if None in results:
        return None, missing, []
    return False, [], []


def ask_for(field: str, p: dict) -> list[str]:
    if field == "effective_type":
        return ["parent_is_public" if p.get("is_subsidiary") else "is_subsidiary"] if p.get("company_type") else ["company_type"]
    if field == "is_small_company":
        need = [f for f in ("company_type", "is_subsidiary", "is_holding", "paid_up_capital_cr", "turnover_cr") if p.get(f) is None]
        return need or ["is_small_company"]
    return [field]


def show(field: str, v) -> str:
    if v is None:
        return "not provided"
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, list):
        return ", ".join(show(field, x) for x in v)
    if field in MONEY:
        return f"Rs {v:g} crore"
    if v == "opc":
        return "One Person Company"
    return f"{v:g}" if isinstance(v, (int, float)) else str(v).capitalize()


YES_NO = {
    "is_listed": ("a listed company", "an unlisted company"), "is_subsidiary": ("a subsidiary", "not a subsidiary"),
    "is_holding": ("a holding company", "not a holding company"), "is_small_company": ("a small company", "not a small company"),
    "parent_is_public": ("the parent is a public company", "the parent is not a public company"),
    "uses_power": ("manufacturing uses power", "manufacturing does not use power"),
    "has_foreign_investment": ("has foreign investment or investment abroad", "has no foreign investment"),
    "has_msme_dues_over_45_days": ("has dues to micro or small suppliers over 45 days", "has no such overdue payments"),
}


def phrase(c: Condition) -> str:
    if c.field in YES_NO and isinstance(c.value, bool):
        return YES_NO[c.field][0 if c.value == (c.op == "==") else 1]
    if c.field in ("company_type", "effective_type"):
        kinds = c.value if isinstance(c.value, list) else [c.value]
        names = " or ".join({"opc": "One Person Company", "section8": "Section 8 company"}.get(k, f"{k} company") for k in kinds)
        return ("not a " if c.op == "!=" else "a ") + names
    return " ".join(f"{LABELS[c.field].lower()} {OP_WORDS[c.op]} {show(c.field, c.value)}".split())


def describe(groups: list[list[Condition]]) -> str:
    if any(not g for g in groups):
        return "Applies to every company"
    seen = []
    for g in groups:
        s = ", ".join(phrase(c) for c in g)
        if s not in seen:
            seen.append(s)
    text = "; or ".join(seen)
    return text[:1].upper() + text[1:]


def factors(groups: list[list[Condition]], p: dict) -> list[dict]:
    out, seen = [], set()
    for c in (c for g in groups for c in g):
        if c.field not in seen:
            seen.add(c.field)
            out.append({"field": c.field, "label": LABELS[c.field], "value": show(c.field, p.get(c.field))})
    return out


def fact(field: str, p: dict) -> str:
    v = p.get(field)
    if field in YES_NO and isinstance(v, bool):
        text = YES_NO[field][0 if v else 1]
        return "it is " + text if text.startswith(("a ", "an ", "not ")) else text.replace("has ", "it has ", 1)
    if field == "effective_type":
        return f"it is treated as a {v} company"
    return f"{LABELS[field].lower()} is {show(field, v)}"


def decide(groups, p: dict, external: str | None) -> dict:
    result, missing, hit = evaluate(groups, p)
    if result is True:
        why = ("It applies to every company." if not hit else
               "The profile meets the test: " + ", ".join(dict.fromkeys(fact(c.field, p) for c in hit)) + ".")
        if external:
            return {"status": "Conditional", "reason_code": "external_condition", "reason": f"{why} One point is still open. {external}", "missing": []}
        return {"status": "Applicable", "reason_code": "test_met", "reason": why, "missing": []}
    if result is None:
        names = ", ".join(LABELS[m].lower() for m in missing)
        return {"status": "Conditional", "reason_code": "missing_information",
                "reason": f"This cannot be settled without: {names}.", "missing": missing}
    fails = []
    for c in (c for g in groups for c in g):
        if check(c, p) is False:
            if c.field == "workers" and p.get("workers") is None:
                s = f"workers cannot exceed the {p['employees']} employees"
            else:
                s = fact(c.field, p)
            if s not in fails:
                fails.append(s)
    return {"status": "Not established", "reason_code": "test_not_met",
            "reason": "The profile does not meet the test: " + ", ".join(fails) + ".", "missing": []}
