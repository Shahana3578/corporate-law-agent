import logging
import uuid

from fastapi import BackgroundTasks, FastAPI, HTTPException

from evaluation.run import evaluate
from .config import load_settings
from .graph import ResearchAgent
from .llm import LLMError
from .schemas import ResearchRequest
from .search import SearchError

logging.basicConfig(level=logging.INFO)
# httpx logs full request URLs, and SerpAPI carries its key in the URL.
logging.getLogger("httpx").setLevel(logging.WARNING)
app = FastAPI(title="Corporate law agent service")
agent = ResearchAgent(load_settings())


@app.get("/health")
def health():
    return {"status": "ok", "mode": agent.mode, "model": agent.s.llm_model, "search": agent.search.name}


@app.post("/research")
def research(request: ResearchRequest):
    try:
        return agent.run(request)
    except (LLMError, SearchError) as e:
        raise HTTPException(502, str(e)) from e
    except Exception as e:
        logging.exception("Research failed")
        raise HTTPException(502, f"Research failed: {type(e).__name__}") from e


jobs: dict[str, dict] = {}


def _evaluate(job: str) -> None:
    try:
        jobs[job] = {"status": "completed", "report": evaluate(agent)}
    except Exception as e:
        logging.exception("Evaluation failed")
        jobs[job] = {"status": "failed", "error": f"{type(e).__name__}: {e}"[:300]}


@app.post("/evaluate", status_code=202)
def start_evaluation(tasks: BackgroundTasks):
    """Live runs can take many minutes, so the caller polls for the report."""
    job = uuid.uuid4().hex
    jobs[job] = {"status": "running"}
    tasks.add_task(_evaluate, job)
    return {"job": job}


@app.get("/evaluate/{job}")
def evaluation_status(job: str):
    if job not in jobs:
        raise HTTPException(404, "Unknown evaluation job. The agent service may have restarted.")
    return jobs[job]
