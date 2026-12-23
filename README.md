# Corporate Law Research and Compliance Agent

Enter a company's details, ask a question in plain English, and see which Indian corporate and labour laws apply, why, and which source says so.

![Research results](docs/screenshots/research-results.png)

> This is a research aid, not legal advice. The 20 benchmark answers are drafts and **no person has verified them yet**.

## Start it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/). In this folder, run:

```
docker compose up --build
```

Then open http://localhost:8080. The first build downloads several packages, so allow a few minutes.

Docker not working on Windows? Run `start-windows.bat` instead. See [Run without Docker](#run-without-docker).

### Demo mode and live mode

| | Demo mode (default) | Live mode |
|---|---|---|
| Keys needed | None | Gemini and Tavily |
| Web search | 37 saved source notes from 23 December 2026 | Live search, official sites first |
| Reading the law | Saved extractions | The AI model reads each page |
| Checks and applicability rules | Same code | Same code |

To go live, copy `.env.example` to `.env`, fill in `GEMINI_API_KEY` and `TAVILY_API_KEY`, and run the command again. OpenAI and SerpAPI also work, as `.env.example` explains.

The default model is `gemini-3.5-flash-lite`, because larger Flash models allow very few free requests a day. A live question stops by itself after about three minutes and shows the reason. If a key is refused, the message on screen says why.

**Tested so far:** the full Docker stack in demo mode, the no-Docker launcher on Linux, and the live code path with simulated model and search replies. `start-windows.bat` has not yet run on a Windows computer. One live question has been answered using the real Gemini and Tavily services. The benchmark scores come from demo mode.

## Architecture

```mermaid
flowchart LR
  U[Browser: React and Tailwind] --> N[NestJS API]
  N --> P[(PostgreSQL)]
  N --> F[FastAPI agent service]
  F --> G[LangGraph: five agents]
  G --> S[Web search]
  G --> L[AI model]
  G --> C[(ChromaDB)]
```

| Folder | Contents |
|---|---|
| `frontend/` | Six screens: Dashboard, Company Profile, AI Legal Research, Research Results, Source Viewer, Evaluation |
| `backend/` | NestJS API: companies, research runs, sources, evaluations |
| `agent-service/app/` | The agents, search, checks and applicability rules |
| `agent-service/evaluation/` | Benchmark questions and metrics |
| `db/init.sql` | Database schema |
| `local/`, `start-windows.bat` | Starter for running without Docker |
| `samples/` | Outputs for the six test scenarios, and an evaluation report |

### The five agents

1. **Query Understanding** decides whether the question is in scope and plans the searches.
2. **Legal Research** searches, stores pages in ChromaDB, retrieves the best passages and drafts possible requirements. If a rule depends on small company status, it looks up that definition too.
3. **Source Verification** checks every draft against the source text and rejects what it cannot confirm. If nothing survives, it sends the research agent back once with a wider search.
4. **Applicability Analysis** compares the company's figures with each limit.
5. **Summary Generation** writes the summary. Each sentence must point to a finding.

## How it limits hallucination

The AI model proposes and ordinary code decides.

- **Quotes** must appear word for word in the retrieved page.
- **Sections** must be mentioned in that page.
- **Thresholds** must appear inside the quoted words.
- **Effective dates** are shown only if the page prints them.
- **Status** comes from comparing numbers in `applicability.py`. The model cannot set it.
- **"Applies to every company"** is accepted only if the source says so.
- **Bills and drafts** are listed as proposals and are never marked applicable.
- **Conflicts** are shown. Official sources and later dates win. If that does not settle it, the status is Conditional.
- **Summary sentences** with a number that is not in the findings are dropped.
- **Interpretation** is shown apart from the statute text.

| Status | Meaning |
|---|---|
| Applicable | The profile meets a verified test |
| Conditional | A fact is missing, an outside condition is open, or sources conflict |
| Not established | The profile does not meet the test, or no test was found |

A blank profile field means "unknown". It is never read as zero or no.

## Evaluation

Open the Evaluation screen and select **Run evaluation**. The 20 questions cover all six scenarios in the brief.

Results of the demo run in `samples/evaluation-report.json`:

| Metric | Result | Meaning |
|---|---|---|
| Faithfulness | 100% | Shown claims that the source text supports |
| Unsupported claim rate | 0% | Shown claims without support |
| Citation precision | 100% | Citations whose quote and section are in the source |
| Citation coverage | 100% | Claims that carry a citation |
| Source authority rate | 32.7% | Citations that point to an official site |
| Precision at 5 | 45.9% | Relevant passages among the top five |
| Recall | 96.0% | Expected laws found in the top 5, or in twice the number of expected laws if that is larger |
| Mean reciprocal rank | 0.86 | How high the first relevant passage ranks |
| Context relevance | 42.4% | Relevant share of all passages read |
| Classification, threshold, section and date accuracy | 100% | Match with the draft benchmark answers |

**Read the 100% scores with care.** In demo mode the saved extractions and the expected answers have the same author, so these scores show that the pipeline works. They do not measure how accurately a live AI model reads the law. Run the evaluation in live mode for that.

Faithfulness is measured by matching text and numbers. It does not judge whether a paraphrased obligation captures every legal nuance.

**To verify the benchmark:** open `agent-service/evaluation/benchmark.json`, check each expected answer against the official text, and fill in `verified_by` and `verified_on`. The dashboard counts them.

## Test scenarios

See [samples/README.md](samples/README.md) for the outputs.

| Scenario | Question to try | What it shows |
|---|---|---|
| Company-specific | Which corporate acts and compliance requirements apply to our company? | A subsidiary cannot be a small company, even below the limits |
| Threshold-based | Does CSR apply to us? | Net worth, turnover and profit tests |
| Recent amendments | Which rules changed recently? | December 2025 small company limits, Labour Codes, pending 2026 Bill |
| Insufficient information | Does CSR apply to us? (with a nearly blank profile) | Asks for the missing figures |
| Unsupported question | What does section 999 of the Companies Act require? | Refuses to answer |
| Conflicting sources | Do we need a safety committee in our factory? | Two government documents differ, so the status is Conditional |

## Screenshots

| | |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Company profile](docs/screenshots/company-profile.png) |
| ![AI legal research](docs/screenshots/ai-legal-research.png) | ![Conflicting figures](docs/screenshots/research-results-conflict.png) |
| ![Source viewer](docs/screenshots/source-viewer.png) | ![Evaluation](docs/screenshots/evaluation.png) |

## Run without Docker

### Windows, one command

Use this if Docker Desktop will not start. It needs 64-bit Windows 10 or 11 and an internet connection, but no admin rights, Python, Node or PostgreSQL.

1. Open the project folder, type `cmd` in the address bar and press Enter.
2. Run `start-windows.bat`.
3. Your browser opens at http://127.0.0.1:8080. If that port is busy, the window shows another address.

Keep the window open while you use the app, and press Ctrl+C to stop. The first run downloads private copies of Node.js and Python. Everything is stored in `%LOCALAPPDATA%\corplaw`, so the project folder stays clean. Delete that folder to remove it all, including saved data.

For live mode, create `.env` in the project folder as described above, then run the command again.

This route uses [PGlite](https://pglite.dev), which is PostgreSQL compiled to WebAssembly, with the same `db/init.sql`. It takes one connection at a time, so it suits one person on one computer. Docker Compose with the full PostgreSQL server is the main setup.

### Mac or Linux

You need Python 3.13 and Node 22.

```
python3 -m venv .venv && .venv/bin/pip install -r agent-service/requirements-dev.txt
for d in local backend frontend; do (cd $d && npm ci); done
(cd backend && npm run build) && (cd frontend && npm run build)
node local/run.mjs "$PWD/.venv/bin/python" "$PWD/.localdata"
```

### Tests

Run `python -m pytest` in `agent-service`, and the benchmark with `python -m evaluation.run`.

To reset the Docker database and delete all saved data, run `docker compose down -v`.

## Known limits

- The saved notes mix short quotes with paraphrase. Several rest on secondary sites because the official pages could not be read. The app labels each one.
- State labour rules are not checked, and most private employers follow them.
- ChromaDB uses simple word-based embeddings, so it needs no model download. A legal embedding model should raise retrieval precision.
- There is no sign-in. The app listens only on your own computer. Add accounts before you host it.
