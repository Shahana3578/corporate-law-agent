"""Stand-in for the language model when there is no API key. It plans with keywords and replays saved extractions.
It proves the pipeline works. It does not measure how well a real model reads law."""
import json
import re

from .config import DATA_DIR
from .schemas import Extraction

# topic: (words that trigger it, search query, titles of the saved extractions it covers)
TOPICS = {
    "small_company": (r"small compan", "small company definition section 2(85) paid-up capital turnover limits", ["Small company status", "Proposed: higher small company limits"]),
    "csr": (r"\bcsr\b|social responsib", "section 135 corporate social responsibility net worth turnover net profit CSR threshold", ["Corporate Social Responsibility", "Proposed: higher CSR profit trigger", "Draft: CSR Rules and Schedule VII changes"]),
    "internal_audit": (r"internal audit", "section 138 internal audit rule 13 private public turnover borrowings", ["Internal audit"]),
    "secretarial_audit": (r"secretarial audit", "section 204 secretarial audit report rule 9 threshold", ["Secretarial audit"]),
    "company_secretary": (r"company secretary|\bkmp\b|key managerial", "section 203 rule 8A whole-time company secretary private paid-up share capital", ["Whole-time company secretary (private company)"]),
    "demat": (r"demat|\b9b\b|physical share", "rule 9B dematerialisation of securities private small company exemption", ["Dematerialisation of securities"]),
    "directors": (r"independent director|wom[ae]n director|board composition", "section 149 independent directors woman director rule 3 rule 4 public", ["Woman director", "Independent directors"]),
    "auditors": (r"statutory auditor|auditor rotation|rotat|appoint an auditor|\bcaro\b", "section 139 auditor appointment rotation CARO 2020 applicability", ["Appointment of statutory auditor", "Auditor rotation", "CARO 2020 reporting by the auditor"]),
    "meetings": (r"board meeting|\bagm\b|general meeting", "section 173 board meetings section 96 annual general meeting", ["Board meetings: four a year", "Board meetings: lighter rule", "Annual general meeting"]),
    "filings": (r"annual return|\broc\b|filing|registrar|file (?:the |our )?financial", "annual return section 92 financial statements filed Registrar section 137", ["Annual return", "Filing of financial statements"]),
    "vigil": (r"vigil|whistle", "vigil mechanism section 177 rule 7 borrowings deposits", ["Vigil mechanism"]),
    "cost_audit": (r"cost audit|cost record", "section 148 cost records cost audit rule 4 turnover", ["Cost audit (non-regulated sectors)"]),
    "deemed_public": (r"deemed (?:to be )?public|subsidiary of a public|parent (?:is|company)", "section 2(71) subsidiary of public company deemed public", ["Private subsidiary treated as a public company"]),
    "msme": (r"msme|micro|small supplier", "MSME-1 return section 405 payments micro small enterprise 45 days", ["MSME-1 half-yearly return"]),
    "ir": (r"standing order|works committee|grievance|industrial relations|labou?r (?:law|code)", "Industrial Relations Code standing orders works committee grievance redressal committee workers", ["Grievance Redressal Committee", "Works Committee", "Standing orders"]),
    "osh": (r"safety|factory|canteen|osh|appointment letter|health check|labou?r (?:law|code)", "Occupational Safety Health Working Conditions Code safety committee factory canteen registration appointment letters", ["Factory status", "Registration of establishment", "Appointment letters and health check-ups", "Safety Committee", "Canteen"]),
    "social_security": (r"provident|\bepf\b|\besi|gratuity|social security|labou?r (?:law|code)", "Code on Social Security EPF ESI gratuity employees establishments", ["Employees' Provident Fund", "Employees' State Insurance", "Gratuity"]),
    "posh": (r"posh|sexual harass|internal committee|board'?s? report", "sexual harassment of women at workplace Internal Committee Board's report disclosure", ["Internal Committee", "Board's report: sexual harassment complaint data"]),
    "fema": (r"\bfla\b|foreign|fema|\bfdi\b|\brbi\b", "FLA return foreign liabilities assets FEMA RBI FDI", ["Foreign Liabilities and Assets return"]),
}
BROAD = re.compile(r"(which|what)\b.{0,40}\b(acts?|laws?|compliances?|requirements?|obligations?|rules)\b(?!.{0,30}\bpenalt)"
                   r"|recent (?:change|amendment)|recently changed|compliance checklist", re.I)
CORPORATE = re.compile(r"compan|corporate|director|sebi|\brbi\b|\bmca\b|shareholder|section \d|employ|labou?r|\bact\b", re.I)
RECENT = re.compile(r"recent|amend|changed|\bnew\b|latest|202[56]", re.I)
RECENT_TOPICS = ["small_company", "csr", "ir", "osh", "social_security", "posh", "msme", "demat"]
FOREIGN = re.compile(r"\b(usa?|united states|delaware|uk|singapore|dubai)\b.*\blaw|\bdivorce|\btraffic|\bgst\b|income.?tax|\bpatent|\btrademark", re.I)


class OfflineLLM:
    offline = True

    def __init__(self):
        data = json.loads((DATA_DIR / "recorded_extractions.json").read_text("utf-8"))
        self.items = [Extraction.model_validate(x) for x in data["extractions"]]

    def reset_usage(self):
        pass

    def time_left(self) -> float:
        return 1e9

    def unread_parts(self) -> int:
        return 0

    def usage(self) -> dict:
        return {"input_tokens": 0, "output_tokens": 0, "calls": 0, "cost_usd": None}

    def understand(self, question: str, profile: dict, today: str) -> dict:
        q = question.lower()
        topics = [k for k, (rx, _, _) in TOPICS.items() if re.search(rx, q)]
        if FOREIGN.search(q) and "fema" not in topics:
            return {"in_scope": False, "intent": "Outside Indian corporate and labour law", "topics": [], "queries": []}
        if not topics:
            m = re.search(r"section\s+(\d+[a-z]*)", q)
            if m:
                topics = [k for k, (_, query, _) in TOPICS.items() if re.search(rf"section {m.group(1)}\b", query)]
            elif BROAD.search(q):
                topics = RECENT_TOPICS if RECENT.search(q) else list(TOPICS)
        if topics:
            queries = [TOPICS[t][1] for t in topics]
        else:
            queries = [question]
        return {"in_scope": bool(topics) or bool(CORPORATE.search(q)), "intent": "Find which requirements apply" if topics else "Unrecognised topic",
                "topics": topics, "queries": queries}

    def extract(self, question: str, plan: dict, chunks: list[dict]) -> tuple[list[Extraction], int]:
        found = {c["source_id"] for c in chunks}
        titles = {t for k in plan["topics"] for t in TOPICS[k][2]}
        return [x for x in self.items if x.source_id in found and x.title in titles], 0

    def summarise(self, question: str, findings: list[dict]) -> list[dict]:
        return []
