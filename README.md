# Data Intelligence & Validation Copilot (POC)

Implements the POC scope from `docs/DESIGN.md` (the original design README):
upload two files → profile schemas → AI-assisted field mapping → natural-language rule generation →
human approval → deterministic validation → explanations → corrections review → Excel/CSV export.

Also includes a separate AI File Transformation workflow: upload one file → describe multiple modifications → review the AI plan → approve execution → preview the generated records → download a new XLSX file.

**Core principle:** LLMs interpret and explain; deterministic code validates; nothing changes without approval.

## Run locally
```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload            # http://localhost:8000/docs
pytest                                    # 9 tests

# frontend (new terminal)
cd frontend && npm install && npm start  # http://localhost:4200 (proxies /api to :8000)
```
Or: `docker compose up --build` → UI on http://localhost:8080.

Try it with `sample_data/reference_shipments.csv` and `sample_data/partner_shipments.csv`
(contains a missing record, a quantity mismatch, an ambiguous date format, a route mismatch, a duplicate and an unexpected record).

## LLM
Default `DVC_LLM_PROVIDER=ollama` uses your local Ollama model (`llama3.1`) for AI-assisted mapping, rule generation, validation insights, exception explanations and file transformation plans. Set `DVC_LLM_PROVIDER=none` only if you intentionally want to disable AI.
For the LLM path, use either `DVC_LLM_PROVIDER=ollama`, `DVC_OLLAMA_MODEL=llama3.1`, or `DVC_LLM_PROVIDER=openai`, `DVC_OPENAI_API_KEY=...`, `DVC_OPENAI_MODEL=gpt-4o-mini`. LLM output is always validated against the strict
rule schema and real column names; explanations are rejected if they contain values not in the evidence.
Only column names/types are sent to the model by default. Sample values remain disabled unless `DVC_LLM_SEND_SAMPLES=true` is explicitly configured. Transformation plans are validated against an allow-list and executed by deterministic pandas code; model-generated Python is never executed.

## AI file transformation
- Upload one CSV/XLSX/XLS file from the **AI File Transformation** navigation item.
- Enter multiple changes in one natural-language prompt. Supported operations: uppercase, lowercase, trim, rename/drop/add column, remove duplicates, replace exact values, and date formatting.
- Review the structured plan and explicitly approve it before execution.
- The backend creates a new `.xlsx` output, stores a transformation summary, and provides paginated record preview and download endpoints.
- Endpoints: `POST /api/v1/transformations/plan`, `POST /api/v1/transformations/execute`, `GET /api/v1/transformations/{id}/preview`, `GET /api/v1/transformations/{id}/download`.
- The uploaded source file is never overwritten. Current POC output is XLSX even when the source is CSV/XLS.

## Layout
- `backend/app/models.py` – strict versioned rule schema (allowlisted operators, nested AND/OR, conditional rules)
- `backend/app/services/engine.py` – deterministic validation engine
- `backend/app/services/{profiler,mapping,rulegen,explain,anomaly,report,llm}.py`
- `backend/app/api.py` – `/api/v1` endpoints from the design doc (plus lists, audit, dashboard, downloads)
- `frontend/` – Angular 21 (standalone, signals): dashboard, upload, schema, rules, run/exceptions, review/export, AI file transformation

## POC simplifications (see design doc for production target)
- No authentication/workspaces: the `X-User` header only labels audit events and is **not** secure.
- JSON-file store + local disk instead of PostgreSQL + object storage; FastAPI `BackgroundTasks` instead of Celery/Redis.
- No virus scanning, encryption at rest, or retention policy yet.
- Run results are reproducible: each run records file checksums, rule version and engine version.


## Local AI setup (Ollama + Llama 3.1)

The application uses Ollama locally for natural-language rule generation, mapping refinement, transformation plans, validation-run insights, and exception explanations. Set `DVC_LLM_PROVIDER=ollama`; the default is now `ollama` and `DVC_OLLAMA_MODEL=llama3.1`.

### 1. Install and start Ollama on your machine

```bash
ollama serve
ollama pull llama3.1
ollama run llama3.1
```

Keep the Ollama service running at `http://localhost:11434`. Verify it with `curl http://localhost:11434/api/tags`, or call `GET http://localhost:8000/api/v1/ai/status` after starting the backend. The status endpoint confirms that the requested model is installed.

### 2. Start the backend locally

From the `backend` directory (important: use the package-qualified ASGI import):

```bash
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
export DVC_LLM_PROVIDER=ollama
export DVC_OLLAMA_URL=http://localhost:11434
export DVC_OLLAMA_MODEL=llama3.1
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Do not run `uvicorn main:app` from the backend directory: the FastAPI object is in `app/main.py`, so the correct import is `app.main:app`.

### 3. Docker Compose

The compose file connects the backend container to Ollama running on the host using `host.docker.internal:11434`. On Linux, the compose file includes the `host-gateway` mapping. Ensure Ollama is listening on an address reachable from Docker (for Linux, start it with `OLLAMA_HOST=0.0.0.0:11434 ollama serve` and restrict access to your trusted local network). Start with:

```bash
docker compose up --build
```

### AI responsibility in validation

The Python validation engine remains authoritative for exact record matching, operators, counts, and pass/fail results. Ollama is actively called to generate rules from the user's prompt and to produce AI validation insights from the actual run results. Opening an exception and selecting **Explain with Ollama** calls the model for evidence-grounded explanation. The model cannot override deterministic validation outcomes. If Ollama is unavailable, the validation run still completes, but its AI insights clearly show `unavailable`; rule generation returns an actionable error instead of silently pretending a heuristic rule was AI-generated.
