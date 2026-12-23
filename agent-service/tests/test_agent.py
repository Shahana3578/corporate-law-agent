import json
import time

import httpx
import pytest

from app import applicability as ap
from app.config import ConfigError, Settings, load_settings
from app.fetcher import FetchError, check_public
from app.graph import ResearchAgent
from app.llm import LiveLLM, LLMError
from app.schemas import CompanyProfile, Condition, Extraction, ResearchRequest
from app.search import LiveSearch, SearchError
from app.sources import authority
from app.verifier import has_date, has_number, has_section, verify

SRC = ("Section 135 (Corporate Social Responsibility), Companies Act, 2013. Every company having net worth of rupees five hundred "
       "crore or more must act. It came into force on 1 April 2014.")
EXAMPLE = dict(company_type="private", industry="Manufacturing", turnover_cr=25, employees=150, paid_up_capital_cr=5, is_subsidiary=True)


def claim(**kw):
    d = dict(source_id="s", act="Companies Act, 2013", section="135", title="CSR", obligation="Set up a CSR committee.",
             quotes=["net worth of rupees five hundred crore or more"], conditions=[[dict(field="net_worth_cr", op=">=", value=500)]])
    return Extraction.model_validate({**d, **kw})


@pytest.mark.parametrize("change,problem", [
    ({}, None),
    ({"quotes": ["net worth of rupees nine hundred crore or more"]}, "quoted passage"),
    ({"conditions": [[dict(field="net_worth_cr", op=">=", value=50)]]}, "Threshold"),
    ({"section": "136"}, "Section 136"),
])
def test_unsupported_claims_are_rejected(change, problem):
    r = verify(claim(**change), SRC)
    assert (r["verdict"] == "rejected") == bool(problem)
    assert not problem or problem in " ".join(r["problems"])


def test_numbers_sections_and_dates():
    assert has_number("two hundred fifty crore", 250) and has_number("1,000 crore", 1000)
    assert not has_number("ten thousand", 10) and not has_number("110 crore", 10) and not has_number("2.10", 2)
    assert has_section("clause (85) of section 2 of the Act", "2(85)") and not has_section("section 2(71)", "2(85)")
    assert not has_section("section 1350", "135")
    assert has_date("dated December 1, 2025", "2025-12-01") and not has_date("December 2025", "2025-12-01")


def test_unknown_is_never_treated_as_no():
    g = [[Condition(field="net_worth_cr", op=">=", value=500)]]
    assert ap.decide(g, {"net_worth_cr": None}, None)["status"] == "Conditional"
    assert ap.decide(g, {"net_worth_cr": 0}, None)["status"] == "Not established"
    w = [[Condition(field="workers", op=">=", value=100)]]
    assert ap.decide(w, {"employees": 150}, None)["status"] == "Conditional"
    assert ap.decide(w, {"employees": 90}, None)["status"] == "Not established"


def test_authority_uses_the_real_host():
    assert authority("https://www.mca.gov.in/x") == "official"
    assert authority("https://mca.gov.in.example.com/") == "secondary"
    assert authority("https://example.com/?u=mca.gov.in") == "secondary"


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://169.254.169.254/latest", "file:///etc/passwd", "http://localhost:5432"])
def test_private_addresses_are_refused(url):
    with pytest.raises(FetchError):
        check_public(url)


def run(q, **p):
    return ResearchAgent().run(ResearchRequest(question=q, profile=CompanyProfile(**p)))


def by_title(r, t):
    return next(x for x in r["requirements"] if x["title"] == t)


def test_brief_example():
    r = run("Which corporate acts and compliance requirements apply to our company?", **EXAMPLE)
    small = by_title(r, "Small company status")
    assert small["status"] == "Not established" and "a subsidiary" in small["reason"]
    assert small["conflict"]["resolved"] and "egazette.gov.in" in small["citations"][0]["url"]
    assert by_title(r, "Annual general meeting")["status"] == "Applicable"
    assert "net_worth_cr" in [m["field"] for m in r["missing_information"]]


def test_bills_and_drafts_are_never_applicable():
    r = run("Does CSR apply to us?", company_type="private", net_profit_cr=50, net_worth_cr=900, turnover_cr=2000)
    assert by_title(r, "Corporate Social Responsibility")["status"] == "Applicable"
    assert all(x["status"] == "Not established" for x in r["requirements"] if x["instrument_status"] != "in_force")


def test_unsupported_questions_get_no_answer():
    assert run("What does section 999 of the Companies Act say?")["answer_status"] == "insufficient_evidence"
    assert run("How do I file for divorce?")["answer_status"] == "out_of_scope"


class FakeSearch:
    name = "tavily"

    def search_many(self, queries, limit=5):
        return [[{"id": "s", "url": "https://www.indiacode.nic.in/x", "title": "Section 135 CSR", "text": SRC, "publisher": "India Code",
                 "published_date": None, "authority": "official", "retrieved_at": "2026-12-23", "recorded": False}] for _ in queries]


def live_agent(monkeypatch, extractions, sentences):
    s = Settings("gemini", "m", "k", "tavily", "k", 1.0, 2.0, "", 5)
    llm = LiveLLM(s)
    replies = iter([{"in_scope": True, "intent": "CSR", "queries": ["CSR section 135"]}, {"requirements": extractions}, {"sentences": sentences}])
    monkeypatch.setattr(llm, "_post", lambda prompt, run: json.dumps(next(replies)))
    return ResearchAgent(s, llm, FakeSearch())


def test_live_path_drops_what_the_model_makes_up(monkeypatch):
    good = claim().model_dump()
    invented = claim(section="136", quotes=["every company must pay a levy of ten crore"]).model_dump()
    agent = live_agent(monkeypatch, [good, invented, {"nonsense": 1}], [
        {"text": "CSR applies because net worth is at least Rs 500 crore.", "requirement_ids": ["R1"]},
        {"text": "The penalty is Rs 77 crore.", "requirement_ids": ["R1"]},
        {"text": "Uncited statement.", "requirement_ids": []}])
    r = agent.run(ResearchRequest(question="Does CSR apply?", profile=CompanyProfile(net_worth_cr=600)))
    assert r["mode"] == "live" and [x["status"] for x in r["requirements"]] == ["Applicable"]
    assert len(r["rejected_claims"]) == 1 and r["stats"]["malformed"] == 1
    assert len(r["summary"]) == 1 and r["stats"]["dropped_sentences"] == 2


def test_model_cannot_claim_a_rule_covers_everyone(monkeypatch):
    x = claim(conditions=[[]], quotes=["net worth of rupees five hundred crore or more"]).model_dump()
    r = live_agent(monkeypatch, [x], []).run(ResearchRequest(question="Does CSR apply?"))
    assert r["requirements"][0]["status"] == "Conditional"


def test_missing_keys_are_reported(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ConfigError):
        load_settings()


def test_two_keys_switch_on_live_mode(monkeypatch):
    for k in ("LLM_PROVIDER", "SEARCH_PROVIDER", "GEMINI_API_KEY", "TAVILY_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    assert load_settings().offline
    monkeypatch.setenv("GEMINI_API_KEY", "a")
    assert load_settings().offline
    monkeypatch.setenv("TAVILY_API_KEY", "b")
    s = load_settings()
    assert (s.llm_provider, s.search_provider) == ("gemini", "tavily")


def test_common_model_formatting_slips_are_tidied():
    x = claim(section="Section 135", conditions=[[dict(field="net_worth_cr", op=">=", value="500"), dict(field="is_listed", op="==", value="False")]])
    assert x.section == "135" and x.conditions[0][0].value == 500 and x.conditions[0][1].value is False
    assert verify(x, SRC)["verdict"] == "verified"


def gemini(monkeypatch, handler, **kw):
    s = Settings("gemini", "m", "k", "tavily", "k", 0, 0, "", 5, **kw)
    monkeypatch.setattr("app.llm.httpx.post", lambda url, **a: handler())
    llm = LiveLLM(s)
    llm.reset_usage()
    return llm


def reply(code, body):
    return httpx.Response(code, json=body, request=httpx.Request("POST", "https://x"))


def test_daily_limit_fails_at_once_with_a_clear_message(monkeypatch):
    calls = []
    body = {"error": {"message": "quota", "details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}, {"retryDelay": "70236s"}]}}
    llm = gemini(monkeypatch, lambda: calls.append(1) or reply(429, body))
    with pytest.raises(LLMError, match="Today's free limit"):
        llm.ask("x")
    assert len(calls) == 1


def test_long_waits_stop_instead_of_hanging(monkeypatch):
    t = time.monotonic()
    body = {"error": {"message": "quota", "details": [{"retryDelay": "40s"}]}}
    with pytest.raises(LLMError, match="Wait one minute"):
        gemini(monkeypatch, lambda: reply(429, body), budget_s=20).ask("x")
    with pytest.raises(LLMError, match="Wait one minute"):
        llm = gemini(monkeypatch, lambda: reply(200, {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}), budget_s=20, rpm=1)
        llm.ask("x")
        llm.ask("x")
    assert time.monotonic() - t < 2


def test_bad_key_is_explained(monkeypatch):
    with pytest.raises(LLMError, match="refused the API key"):
        gemini(monkeypatch, lambda: reply(400, {"error": {"message": "API key not valid."}})).ask("x")


def test_search_uses_page_text_and_reads_each_page_once(monkeypatch):
    fetched = []
    results = [{"url": "https://www.mca.gov.in/a", "title": "A", "raw_content": SRC * 3}, {"url": "https://slow.example/b", "title": "B", "raw_content": None}]
    monkeypatch.setattr("app.search.httpx.post", lambda url, **a: reply(200, {"results": results}))
    monkeypatch.setattr("app.search.fetch_text", lambda u: fetched.append(u) or SRC)
    out = LiveSearch(Settings("gemini", "m", "k", "tavily", "k", 0, 0, "", 5)).search_many(["q1", "q2"])
    assert [len(x) for x in out] == [2, 2] and fetched == ["https://slow.example/b"]


def test_search_key_problem_is_explained(monkeypatch):
    monkeypatch.setattr("app.search.httpx.post", lambda url, **a: reply(401, {}))
    with pytest.raises(SearchError, match="TAVILY_API_KEY"):
        LiveSearch(Settings("gemini", "m", "k", "tavily", "k", 0, 0, "", 5)).search_many(["q"])
