"""Runs the benchmark. From the command line: python -m evaluation.run"""
import json
import logging
import statistics
from datetime import datetime, timezone
from pathlib import Path

from app.schemas import ResearchRequest
from . import metrics as m

K = 5
BENCHMARK = Path(__file__).with_name("benchmark.json")


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.fmean(xs), 4) if xs else None


def evaluate(agent) -> dict:
    queries = json.loads(BENCHMARK.read_text("utf-8"))["queries"]
    rows, all_claims, cites, rets, stats = [], [], [], [], []
    status_ok = proposed = rejected = 0
    tally = {k: [0, 0] for k in ("classification", "threshold", "section", "date")}
    for q in queries:
        row = {"id": q["id"], "scenario": q["scenario"], "question": q["question"], "expected_status": q["expected_answer_status"],
               "verified_by": q["verified_by"], "error": None, "checks": []}
        rows.append(row)
        try:
            res = agent.run(ResearchRequest(question=q["question"], profile=q["profile"]))
        except Exception as e:
            logging.exception("Benchmark %s failed", q["id"])
            row.update(error=f"{type(e).__name__}: {e}"[:300], passed=False)
            for x in q["expected"]:
                tally["classification"][1] += 1
                tally["section"][1] += 1
                tally["threshold"][1] += bool(x["thresholds"])
                tally["date"][1] += bool(x["effective_date"])
            continue
        stats.append(res["stats"])
        cs = m.claims(res)
        all_claims += cs
        texts = {s["id"]: s["text"] for s in res["sources"]}
        for r in res["requirements"]:
            for c in r["citations"]:
                cites.append({"official": c["authority"] == "official", "ok": m.has_quote(texts.get(c["source_id"], ""), c["quote"])
                              and m.has_section(texts.get(c["source_id"], ""), r["section"])})
        proposed += res["stats"]["proposed"]
        rejected += len(res["rejected_claims"]) + res["stats"]["malformed"]
        rets.append(m.retrieval(res, q["expected"], K))
        right_status = res["answer_status"] == q["expected_answer_status"]
        status_ok += right_status
        for x in q["expected"]:
            got = m.find(x, res["requirements"])
            nums = {float(c["value"]) for g in (got or {}).get("conditions", []) for c in g
                    if isinstance(c["value"], (int, float)) and not isinstance(c["value"], bool)}
            chk = {"requirement": f"{x['act']}, s. {x['section']}", "expected": x["status"], "got": got["status"] if got else "Missing",
                   "classification": bool(got) and got["status"] == x["status"],
                   "section": bool(got) and m.section_key(got["section"]) == m.section_key(x["section"]),
                   "threshold": set(map(float, x["thresholds"])) <= nums if x["thresholds"] else None,
                   "date": bool(got) and got["effective_date"] == x["effective_date"] if x["effective_date"] else None}
            row["checks"].append(chk)
            for k in tally:
                if chk[k] is not None:
                    tally[k][1] += 1
                    tally[k][0] += chk[k]
        row.update(got_status=res["answer_status"], latency_ms=res["stats"]["latency_ms"],
                   tokens=res["stats"]["input_tokens"] + res["stats"]["output_tokens"],
                   unsupported=sum(not c["ok"] for c in cs),
                   passed=right_status and all(v is not False for c in row["checks"] for v in c.values()))
    n = len(queries)
    rets = [r for r in rets if r]
    faithful = m.ratio(sum(c["ok"] for c in all_claims), len(all_claims))
    costs = [s["cost_usd"] for s in stats]
    verified = sum(bool(q["verified_by"]) for q in queries)
    return {
        "ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "mode": agent.mode,
        "model": agent.s.llm_model, "search": agent.search.name, "query_count": n, "human_verified_count": verified, "k": K,
        "metrics": {
            "reliability": {
                "faithfulness": faithful, "unsupported_claim_rate": None if faithful is None else round(1 - faithful, 4),
                "citation_precision": m.ratio(sum(c["ok"] for c in cites), len(cites)),
                "citation_coverage": m.ratio(sum(c["cited"] for c in all_claims), len(all_claims)),
                "source_authority_rate": m.ratio(sum(c["official"] for c in cites), len(cites)),
                "draft_rejection_rate": m.ratio(rejected, proposed)},
            "retrieval": {"precision_at_k": mean([r["precision"] for r in rets]), "recall_at_k": mean([r["recall"] for r in rets]),
                          "mrr": mean([r["rr"] for r in rets]), "context_relevance": mean([r["context"] for r in rets])},
            "applicability": {"answer_status_accuracy": m.ratio(status_ok, n),
                              "classification_accuracy": m.ratio(*tally["classification"]), "threshold_accuracy": m.ratio(*tally["threshold"]),
                              "section_accuracy": m.ratio(*tally["section"]), "effective_date_accuracy": m.ratio(*tally["date"])},
            "system": {"avg_latency_ms": mean([s["latency_ms"] for s in stats]),
                       "avg_tokens": mean([s["input_tokens"] + s["output_tokens"] for s in stats]),
                       "avg_cost_usd": mean(costs) if costs and None not in costs else None,
                       "failure_rate": m.ratio(n - len(stats), n)}},
        "queries": rows,
    }


if __name__ == "__main__":
    from app.graph import ResearchAgent
    report = evaluate(ResearchAgent())
    Path("evaluation-report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), "utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "queries"}, indent=1))
    for r in report["queries"]:
        print(r["id"], "pass" if r["passed"] else "FAIL", r.get("got_status"), r["error"] or "",
              [c for c in r["checks"] if False in c.values()] or "")
