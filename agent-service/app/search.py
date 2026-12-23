import json
import logging
import math
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256

import httpx

from .config import DATA_DIR, Settings
from .fetcher import MAX_CHARS, fetch_text
from .sources import SEARCH_DOMAINS, authority

log = logging.getLogger(__name__)
STOP = set("a an and any are as at be by does do for from has have i if in is it its me my need needs of on or our please section "
           "should tell that the their there this to under us we what when which who will with would you your company companies "
           "act apply applies applicable rs crore india indian law rule rules requirement requirements".split())


def words(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w not in STOP:
            out.append(w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w)
    return out


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class RecordedSearch:
    """Searches the saved reader notes. Used for the demo and tests; it never touches the network."""
    name = "recorded"

    def __init__(self):
        self.docs = json.loads((DATA_DIR / "recorded_sources.json").read_text("utf-8"))["sources"]
        self.bags = [Counter(words(d["title"] + " " + d["title"] + " " + d["text"])) for d in self.docs]
        df = Counter(w for b in self.bags for w in b)
        self.idf = {w: math.log(1 + len(self.docs) / n) for w, n in df.items()}

    def search_many(self, queries: list[str], limit: int = 5) -> list[list[dict]]:
        return [self.search(q, limit) for q in queries]

    def search(self, query: str, limit: int = 5) -> list[dict]:
        terms = set(words(query))
        if not terms:
            return []
        scored = []
        for doc, bag in zip(self.docs, self.bags):
            hits = [w for w in terms if w in bag]
            if len(hits) / len(terms) < 0.3:
                continue
            size = sum(bag.values())
            score = sum(self.idf[w] * bag[w] / (bag[w] + 0.5 + size / 150) for w in hits)
            scored.append((score, doc))
        scored.sort(key=lambda t: -t[0])
        return [{**{k: d.get(k) for k in ("id", "url", "title", "publisher", "published_date", "text")},
                 "authority": authority(d["url"]), "retrieved_at": d["recorded_on"], "recorded": True}
                for _, d in scored[:limit]]


class SearchError(RuntimeError):
    pass


class LiveSearch:
    def __init__(self, s: Settings):
        self.name, self.key = s.search_provider, s.search_api_key

    def _hits(self, query: str, official: bool, limit: int) -> list[dict]:
        try:
            if self.name == "tavily":
                # Tavily also returns the page text, which is much faster than opening slow government sites.
                body = {"query": query, "max_results": limit, "search_depth": "basic", "include_raw_content": "text"}
                if official:
                    body["include_domains"] = SEARCH_DOMAINS
                r = httpx.post("https://api.tavily.com/search", json=body, timeout=20,
                               headers={"Authorization": f"Bearer {self.key}"})
            else:
                if official:
                    query += " (" + " OR ".join(f"site:{d}" for d in SEARCH_DOMAINS) + ")"
                r = httpx.get("https://serpapi.com/search.json", timeout=20,
                              params={"engine": "google", "q": query, "num": limit, "gl": "in", "api_key": self.key})
        except httpx.HTTPError as e:  # SerpAPI has its key in the URL, so the URL must stay out of the message
            raise SearchError(f"The search service did not answer ({type(e).__name__}).") from None
        if r.status_code in (401, 403):
            raise SearchError(f"The search service refused the {self.name.upper()}_API_KEY. Check it in your .env file.")
        if r.status_code in (429, 432, 433):
            raise SearchError("The search service says its usage limit is reached.")
        if r.is_error:
            raise SearchError(f"The search service answered {r.status_code}.")
        if self.name == "tavily":
            return [{"url": x["url"], "title": x.get("title") or x["url"], "published_date": x.get("published_date"),
                     "text": (x.get("raw_content") or "")[:MAX_CHARS]} for x in r.json().get("results", [])]
        return [{"url": x["link"], "title": x.get("title") or x["link"], "published_date": x.get("date"), "text": ""}
                for x in r.json().get("organic_results", [])[:limit]]

    def search_many(self, queries: list[str], limit: int = 5) -> list[list[dict]]:
        """Runs every search at once, then reads each distinct page once."""
        jobs = [(q, official, n) for q in queries for official, n in ((True, limit), (False, 3))]
        errors, per_query, pages = [], {q: [] for q in queries}, {}

        def hits(job):
            try:
                return self._hits(*job)
            except SearchError as e:
                errors.append(str(e))
                return []

        def load(h):
            try:
                text = h["text"] if len(h["text"].strip()) >= 300 else fetch_text(h["url"])
                return {**h, "text": text, "id": sha256(h["url"].encode()).hexdigest()[:16], "publisher": httpx.URL(h["url"]).host,
                        "authority": authority(h["url"]), "retrieved_at": now(), "recorded": False}
            except Exception as e:
                log.warning("Skipped %s: %s", h["url"], e)
                return None
        with ThreadPoolExecutor(8) as pool:
            for (q, _, _), found in zip(jobs, pool.map(hits, jobs)):
                for h in found:
                    pages.setdefault(h["url"], h)
                    if h["url"] not in per_query[q]:
                        per_query[q].append(h["url"])
            if errors and not pages:
                raise SearchError(errors[0])
            loaded = dict(zip(pages, pool.map(load, pages.values())))
        return [[loaded[u] for u in per_query[q] if loaded[u]] for q in queries]


def make_search(s: Settings):
    return RecordedSearch() if s.search_provider == "recorded" else LiveSearch(s)
