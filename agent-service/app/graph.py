"""The five agents, joined with LangGraph.

understand -> research -> verify -> analyse -> summarise
                 ^__________|  one wider search if nothing survives checking
"""
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import applicability as ap
from .config import Settings, load_settings
from .llm import LiveLLM
from .offline import OfflineLLM
from .schemas import ResearchRequest
from .search import make_search
from .store import EvidenceStore
from .verifier import has_number, norm, verify

IST = timezone(timedelta(hours=5, minutes=30))
SMALL_QUERY = "small company definition section 2(85) paid-up capital turnover limits"
UNIVERSAL = re.compile(r"\b(every|all|any|each)\b[^.]{0,40}\b(compan|employer|establishment|employee|firm)", re.I)
HEDGE = re.compile(r"\b(may|might|if|depend|condition|not|unless|could|propos|draft|bill|unclear|need)", re.I)


class State(TypedDict, total=False):
    request: ResearchRequest
    today: str
    plan: dict
    attempts: int
    queries_run: list[str]
    sources: dict[str, dict]
    chunks: list[dict]
    ranking: list[dict]
    proposals: list[Any]
    malformed: int
    verified: list[tuple]
    rejected: list[dict]
    requirements: list[dict]
    notes: list[str]
    assumptions: list[str]
    summary: list[dict]
    dropped_sentences: int
    answer_status: str
    trace: list[dict]


def act_key(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", norm(s).removeprefix("the ").replace(" and ", " "))


class ResearchAgent:
    def __init__(self, settings: Settings | None = None, llm=None, search=None):
        self.s = settings or load_settings()
        self.llm = llm or (OfflineLLM() if self.s.offline else LiveLLM(self.s))
        self.search = search or make_search(self.s)

    @property
    def mode(self) -> str:
        return "demo" if self.s.offline or self.search.name == "recorded" else "live"

    # Agent 1
    def understand(self, st: State) -> dict:
        r = st["request"]
        plan = self.llm.understand(r.question, r.profile.model_dump(), st["today"])
        return {"plan": plan, "trace": self._log(st, "Query Understanding",
                f"{plan['intent']}. Planned {len(plan['queries'])} searches." if plan["in_scope"] else "The question is outside the supported scope.")}

    # Agent 2
    def research(self, st: State, store: EvidenceStore) -> dict:
        q = st["request"].question
        attempt = st.get("attempts", 0)
        queries = st["plan"]["queries"] if not attempt else [q, q + " Companies Act 2013 Labour Code threshold official text"]
        sources, chunks = dict(st.get("sources", {})), {c["chunk_id"]: c for c in st.get("chunks", [])}
        ranking = list(st.get("ranking", []))

        def run(queries):
            for query, docs in zip(queries, self.search.search_many(queries)):
                for d in docs:
                    sources[d["id"]] = d
                store.add(docs)
                for rank, c in enumerate(store.query(query, self.s.top_k), 1):
                    chunks.setdefault(c["chunk_id"], c)
                    ranking.append({"query": query, "rank": rank, "source_id": c["source_id"], "chunk_id": c["chunk_id"], "text": c["text"]})
        run(queries)
        got, bad = self.llm.extract(q, st["plan"], list(chunks.values()))
        uses_small = any(c.field == "is_small_company" for x in got for g in x.conditions or [] for c in g)
        if uses_small and not any(x.derives for x in got) and self.llm.time_left() > 40:
            # Another rule turns on small company status, so look that definition up too.
            before = set(chunks)
            run([SMALL_QUERY])
            queries = [*queries, SMALL_QUERY]
            fresh = [c for i, c in chunks.items() if i not in before] or list(chunks.values())
            plan = {**st["plan"], "topics": ["small_company"]}
            more, b2 = self.llm.extract("What is a small company under section 2(85) of the Companies Act, 2013?", plan,
                                        list(chunks.values()) if self.llm.offline else fresh)
            got += [x for x in more if x.derives]
            bad += b2
        n_off = sum(d["authority"] == "official" for d in sources.values())
        return {"attempts": attempt + 1, "queries_run": st.get("queries_run", []) + queries, "sources": sources,
                "chunks": list(chunks.values()), "ranking": ranking, "proposals": got, "malformed": st.get("malformed", 0) + bad,
                "trace": self._log(st, "Legal Research", f"Read {len(sources)} sources ({n_off} official) and noted {len(got)} possible requirements.")}

    # Agent 3
    def verify(self, st: State) -> dict:
        ok, rejected = [], []
        for x in st["proposals"]:
            v = verify(x, st["sources"][x.source_id]["text"])
            if v["verdict"] == "verified":
                ok.append((x, v))
            else:
                src = st["sources"][x.source_id]
                rejected.append({"title": x.title, "act": x.act, "section": x.section, "source_url": src["url"], "problems": v["problems"]})
        named = re.findall(r"section\s+(\d+[a-z]*)", st["request"].question.lower())
        if named:
            # A question about a named section is only answered from evidence about that section.
            ok = [(x, v) for x, v in ok if x.derives or any(re.match(rf"{n}(?![0-9a-z])", x.section.lower()) for n in named)]
            if not any(re.match(rf"{n}(?![0-9a-z])", x.section.lower()) for n in named for x, _ in ok):
                ok = []
        return {"verified": ok, "rejected": rejected,
                "trace": self._log(st, "Source Verification", f"{len(ok)} passed the quote, section and threshold checks. {len(rejected)} were rejected.")}

    # Agent 4
    def analyse(self, st: State) -> dict:
        profile, assumed = ap.derive(st["request"].profile.model_dump())
        type_note = profile.pop("_type_note", False)
        groups: dict[tuple, list] = {}
        for x, v in st["verified"]:
            rule = re.sub(r"[^a-z0-9]", "", (x.rule or "").lower()) if x.instrument_status != "in_force" else ""
            groups.setdefault((act_key(x.act), re.sub(r"\s", "", x.section.lower()), x.instrument_status != "in_force", rule), []).append((x, v))
        ordered = sorted(groups.values(), key=lambda g: not any(x.derives for x, _ in g))
        reqs, notes = [], []
        for g in ordered:
            r = self._merge(g, st, profile)
            if r["derives"] and r["instrument_status"] == "in_force" and not r["unresolved"]:
                profile["is_small_company"] = r["_result"]
            reqs.append(r)
        fields = {f["field"] for r in reqs for f in r["company_factors"]}
        if type_note and "effective_type" not in fields:
            assumed = [a for a in assumed if "parent" not in a]
        for r in reqs:
            if r["conflict"]:
                notes.append(f"{r['title']}: {r['conflict']['summary']}")
            if all(c["authority"] == "secondary" for c in r["citations"]) and r["instrument_status"] == "in_force":
                r["secondary_only"] = True
        n = sum(1 for r in reqs if r.get("secondary_only"))
        if n:
            notes.append(f"Findings that rest only on secondary sources: {n} of {len(reqs)}. Check them against the official text before you act.")
        if st["rejected"]:
            notes.append(f"Claims left out because the source did not support them: {len(st['rejected'])}.")
        if self.llm.unread_parts():
            notes.append("The AI model could not read some of the pages found, so this answer may be incomplete. Ask again to retry.")
        if any(r["category"] == "labour_law" for r in reqs):
            notes.append("Labour rules can differ by state. The state was not checked.")
        order = {"Applicable": 0, "Conditional": 1, "Not established": 2}
        reqs.sort(key=lambda r: (r["instrument_status"] != "in_force", order[r["status"]]))
        for i, r in enumerate(reqs, 1):
            r["id"] = f"R{i}"
            for k in ("_result", "derives", "unresolved"):
                r.pop(k)
        counts = {s: sum(r["status"] == s and r["instrument_status"] == "in_force" for r in reqs) for s in order}
        return {"requirements": reqs, "notes": notes, "assumptions": assumed,
                "trace": self._log(st, "Applicability Analysis", ", ".join(f"{v} {k.lower()}" for k, v in counts.items()) + ".")}

    def _merge(self, g: list, st: State, profile: dict) -> dict:
        def sig(x):
            return sorted({(c.field, c.op, float(c.value)) for gr in x.conditions or [] for c in gr
                           if isinstance(c.value, (int, float)) and not isinstance(c.value, bool)})

        def eff(x, v):
            return x.effective_date if x.effective_date and v["date_found"] else ""

        def rank(item):
            x, v = item
            s = st["sources"][x.source_id]
            return (s["authority"] == "official", eff(x, v), s.get("published_date") or "")
        g = sorted(g, key=rank, reverse=True)
        x, v = g[0]
        src = st["sources"][x.source_id]
        external = x.external_condition
        conds = x.conditions
        same = [(y, w) for y, w in g if sig(y) == sig(x)]
        other = [(y, w) for y, w in g if sig(y) != sig(x)]
        if conds is not None and any(not c for c in conds) and not any(UNIVERSAL.search(q) for _, w in same for q in w["good_quotes"]):
            external = "The passage found does not say which companies it covers."
        if conds is None or x.instrument_status != "in_force" or eff(x, v) > st["today"]:
            result = None
            reason = ("The sources found do not give a test that can be checked against the profile." if conds is None else
                      f"This is a {x.instrument_status}, not law in force." if x.instrument_status != "in_force" else
                      f"This takes effect on {eff(x, v)}, which is still in the future.")
            d = {"status": "Not established", "reason_code": "no_test" if conds is None else "not_in_force", "reason": reason, "missing": []}
        else:
            result = ap.evaluate(conds, profile)[0]
            d = ap.decide(conds, profile, external)
        conflict, unresolved = None, False
        if other:
            for y, w in other:
                s = st["sources"][y.source_id]
                newer = (s["authority"] == "official" and (s.get("published_date") or "") > (src.get("published_date") or "")) or eff(y, w) > eff(x, v)
                if newer and ap.evaluate(y.conditions or [], profile)[0] != result:
                    unresolved = True
            alts = [{"threshold": ap.describe(y.conditions) if y.conditions else "Not stated", "source_id": y.source_id,
                     "source_title": st["sources"][y.source_id]["title"], "url": st["sources"][y.source_id]["url"],
                     "authority": st["sources"][y.source_id]["authority"], "quote": w["good_quotes"][0]} for y, w in other]
            if unresolved:
                d = {"status": "Conditional", "reason_code": "conflicting_sources", "missing": d["missing"],
                     "reason": "Sources disagree on the test and neither is clearly newer or stronger. " + d["reason"]}
                text = "Sources disagree and the point is not settled. A person should check the official text."
            else:
                why = "it is official" if src["authority"] == "official" and all(a["authority"] != "official" for a in alts) else "it states the later date"
                text = f"{len(other)} other source{'s' if len(other) > 1 else ''} gave different limits and may be out of date. The result uses “{src['title']}” because {why}."
            conflict = {"resolved": not unresolved, "summary": text, "alternatives": alts}
        cites = [{"source_id": y.source_id, "title": st["sources"][y.source_id]["title"], "url": st["sources"][y.source_id]["url"],
                  "publisher": st["sources"][y.source_id]["publisher"], "authority": st["sources"][y.source_id]["authority"],
                  "retrieved_at": st["sources"][y.source_id]["retrieved_at"], "quote": q} for y, w in same for q in w["good_quotes"]]
        dates = [eff(y, w) for y, w in same if eff(y, w)]
        rules = [y.rule for y, _ in same if y.rule]
        return {"act": x.act, "section": x.section, "rule": rules[0] if rules else None, "title": x.title, "category": x.category,
                "obligation": x.obligation, **d, "threshold": ap.describe(conds) if conds else "Not stated in the sources found",
                "conditions": [[c.model_dump() for c in gr] for gr in conds or []],
                "company_factors": ap.factors(conds or [], profile), "effective_date": max(dates) if dates else None,
                "instrument_status": x.instrument_status, "external_condition": external, "interpretation_note": x.interpretation_note,
                "conflict": conflict, "citations": cites, "secondary_only": False, "derives": x.derives, "unresolved": unresolved, "_result": result}

    # Agent 5
    def summarise(self, st: State) -> dict:
        reqs = st.get("requirements", [])
        live = [r for r in reqs if r["instrument_status"] == "in_force"]
        if not st["plan"]["in_scope"]:
            status = "out_of_scope"
            lines = [{"text": "This question is outside Indian corporate and labour law, so no answer is given.", "requirement_ids": [], "kind": "system"}]
        elif not reqs:
            status = "insufficient_evidence"
            lines = [{"text": "There is not enough evidence to answer this. No source text was found that supports a reliable answer.",
                      "requirement_ids": [], "kind": "system"}]
        else:
            waiting = [r for r in live if r["reason_code"] == "missing_information"]
            status = "insufficient_information" if live and len(waiting) * 2 >= len(live) else "answered"
            lines = self._template(reqs, live)
        dropped = 0
        if reqs:
            by_id = {r["id"]: r for r in reqs}
            good = []
            for s in self.llm.summarise(st["request"].question, reqs):
                ids = [i for i in s.get("requirement_ids") or [] if i in by_id]
                if ids and self._sentence_ok(s["text"], [by_id[i] for i in ids]):
                    good.append({"text": s["text"], "requirement_ids": ids, "kind": "statutory"})
                else:
                    dropped += 1
            if good:
                lines = good
        return {"summary": lines, "answer_status": status, "dropped_sentences": dropped,
                "trace": self._log(st, "Summary Generation", f"Wrote {len(lines)} summary lines" + (f" and dropped {dropped} unsupported ones." if dropped else "."))}

    @staticmethod
    def _sentence_ok(text: str, rs: list[dict]) -> bool:
        base = " ".join(str(r[k]) for r in rs for k in ("act", "section", "rule", "title", "obligation", "threshold", "reason", "effective_date"))
        base += " " + " ".join(c["quote"] for r in rs for c in r["citations"])
        numbers = re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))
        if any(n not in re.findall(r"\d+(?:\.\d+)?", base.replace(",", "")) and not has_number(base, float(n)) for n in numbers):
            return False
        return all(r["status"] == "Applicable" for r in rs) or bool(HEDGE.search(text))

    @staticmethod
    def _template(reqs: list[dict], live: list[dict]) -> list[dict]:
        out = []
        if len(live) <= 3:
            for r in live:
                end = f" {r['obligation']}" if r["status"] == "Applicable" else ""
                out.append({"text": f"{r['title']}: {r['status'].lower()}. {r['reason']}{end}", "requirement_ids": [r["id"]], "kind": "statutory"})
            live = []

        def line(rs, start, end="."):
            if rs:
                names = ", ".join(r["title"] for r in rs[:6]) + (f" and {len(rs) - 6} more" if len(rs) > 6 else "")
                out.append({"text": f"{start}: {names}{end}", "requirement_ids": [r["id"] for r in rs], "kind": "statutory"})
        by = lambda s: [r for r in live if r["status"] == s]
        a, c, n = by("Applicable"), by("Conditional"), by("Not established")
        line(a, f"{len(a)} requirement{'s apply' if len(a) != 1 else ' applies'} to this company")
        line(c, f"{len(c)} may apply, depending on facts that are not settled")
        line(n, f"{len(n)} {'are' if len(n) != 1 else 'is'} not established on the figures given")
        line([r for r in reqs if r["instrument_status"] != "in_force"], "Watch these proposals, which are not law yet")
        return out

    def _log(self, st: State, agent: str, text: str) -> list[dict]:
        t = time.perf_counter()
        prev = st.get("trace", [])
        return prev + [{"agent": agent, "summary": text, "_t": t}]

    def run(self, request: ResearchRequest) -> dict:
        start = time.perf_counter()
        self.llm.reset_usage()
        store = EvidenceStore(self.s.chroma_dir)
        g = StateGraph(State)
        g.add_node("understand", self.understand)
        g.add_node("research", lambda st: self.research(st, store))
        g.add_node("verify", self.verify)
        g.add_node("analyse", self.analyse)
        g.add_node("summarise", self.summarise)
        g.add_edge(START, "understand")
        g.add_conditional_edges("understand", lambda st: "research" if st["plan"]["in_scope"] else "summarise", ["research", "summarise"])
        g.add_edge("research", "verify")
        g.add_conditional_edges("verify", lambda st: "analyse" if st["verified"] else ("research" if st["attempts"] < 2 and self.llm.time_left() > 60 else "summarise"),
                                ["analyse", "research", "summarise"])
        g.add_edge("analyse", "summarise")
        g.add_edge("summarise", END)
        try:
            st = g.compile().invoke({"request": request, "today": datetime.now(IST).date().isoformat()})
        finally:
            store.close()
        reqs = st.get("requirements", [])
        cited = {c["source_id"] for r in reqs for c in r["citations"]} | {a["source_id"] for r in reqs if r["conflict"] for a in r["conflict"]["alternatives"]}
        prev, trace = start, []
        for t in st["trace"]:
            trace.append({"agent": t["agent"], "summary": t["summary"], "ms": round((t["_t"] - prev) * 1000)})
            prev = t["_t"]
        missing: dict[str, list[str]] = {}
        for r in reqs:
            for m in r["missing"]:
                missing.setdefault(m, []).append(r["title"])
        return {
            "run_id": str(uuid.uuid4()), "question": request.question, "mode": self.mode, "answer_status": st["answer_status"],
            "answered_on": st["today"], "summary": st["summary"], "requirements": reqs,
            "missing_information": [{"field": k, "label": ap.LABELS[k], "affects": v} for k, v in missing.items()],
            "uncertainty_notes": st.get("notes", []), "assumptions": st.get("assumptions", []), "rejected_claims": st.get("rejected", []),
            "sources": [{**{k: s.get(k) for k in ("id", "url", "title", "publisher", "published_date", "retrieved_at", "authority", "recorded")},
                         "cited": s["id"] in cited, "text": self._trim(s, reqs)} for s in st.get("sources", {}).values()],
            "trace": trace, "retrieval": st.get("ranking", []),
            "stats": {"latency_ms": round((time.perf_counter() - start) * 1000), "model": self.s.llm_model, "search": self.search.name,
                      "proposed": len(st.get("proposals", [])) + st.get("malformed", 0), "malformed": st.get("malformed", 0),
                      "dropped_sentences": st.get("dropped_sentences", 0), **self.llm.usage()},
        }

    @staticmethod
    def _trim(s: dict, reqs: list[dict]) -> str:
        """Long pages are cut to the parts around each quotation."""
        text = " ".join(s["text"].split())
        if len(text) <= 20000:
            return text
        low, parts, last = text.lower(), [], -1
        spots = sorted(p for r in reqs for c in r["citations"] if c["source_id"] == s["id"]
                       if (p := low.find(" ".join(c["quote"].split()).lower())) >= 0)
        for p in spots:
            if p > last:
                last = p + 2500
                parts.append(text[max(0, p - 800):last])
        return " [...] ".join(parts)[:60000] or text[:4000]
