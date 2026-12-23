"""Metric definitions. The README explains each one in plain words."""
import re

from app.applicability import FIELDS
from app.graph import act_key
from app.verifier import has_number, has_quote, has_section, norm


def section_key(s: str) -> str:
    return re.sub(r"\s", "", s.lower())


def find(expected: dict, reqs: list[dict]) -> dict | None:
    live = [r for r in reqs if r["instrument_status"] == "in_force" and act_key(r["act"]) == act_key(expected["act"])]
    want = section_key(expected["section"])
    for r in live:
        if section_key(r["section"]) == want:
            return r
    base = want.split("(")[0]
    return next((r for r in live if section_key(r["section"]).split("(")[0] == base), None)


def claims(result: dict) -> list[dict]:
    """Splits each requirement into single claims and re-checks each one against the stored source text."""
    texts = {s["id"]: s["text"] for s in result["sources"]}
    out = []
    for r in result["requirements"]:
        cited = [texts.get(c["source_id"], "") for c in r["citations"]]
        quotes = [c["quote"] for c in r["citations"]]
        out.append({"kind": "section", "cited": bool(cited), "ok": any(has_section(t, r["section"]) for t in cited)})
        for c in (c for g in r["conditions"] for c in g):
            v = c["value"]
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v and not (c["field"] == "employees" and v == 1):
                out.append({"kind": "threshold", "cited": bool(cited), "ok": c["field"] in FIELDS and any(has_number(q, v) for q in quotes)})
        out.append({"kind": "obligation", "cited": bool(cited), "ok": bool(cited) and all(has_quote(texts.get(c["source_id"], ""), c["quote"]) for c in r["citations"])})
    ids = {r["id"] for r in result["requirements"]}
    for s in result["summary"]:
        if s["kind"] != "system":
            linked = bool(s["requirement_ids"]) and set(s["requirement_ids"]) <= ids
            out.append({"kind": "summary", "cited": linked, "ok": linked})
    return out


def ratio(a: float, b: float) -> float | None:
    return round(a / b, 4) if b else None


def relevant(text: str, markers: list[str]) -> bool:
    t = norm(text)
    return all(norm(m) in t for m in markers)


def retrieval(result: dict, expected: list[dict], k: int) -> dict | None:
    if not expected or not result["retrieval"]:
        return None
    # Best rank of each passage across the searches, so a broad question is one merged list.
    best: dict[str, dict] = {}
    for row in sorted(result["retrieval"], key=lambda r: r["rank"]):
        best.setdefault(row["chunk_id"], row)
    ranked = list(best.values())
    top = ranked[:k]
    hit = lambda row: any(relevant(row["text"], e["relevance_markers"]) for e in expected)
    first = next((i for i, row in enumerate(ranked, 1) if hit(row)), None)
    wide = max(k, 2 * len(expected))
    return {"precision": sum(map(hit, top)) / len(top),
            "recall": sum(any(relevant(row["text"], e["relevance_markers"]) for row in ranked[:wide]) for e in expected) / len(expected),
            "rr": 1 / first if first else 0.0,
            "context": sum(map(hit, ranked)) / len(ranked)}
