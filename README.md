# Florence Ops Assistant

Credential-aware **shift staffing assistant** for a healthcare staffing operations team.

## Problem statement

Ops coordinators fill last-minute facility shifts under tight credentialing rules. Doing that by hand means reading facility policies, checking licenses/certs for expiry, verifying availability, deciding eligibility, then drafting outreach — slow, and a wrong placement is a compliance/safety risk.

**This app automates that workflow end-to-end:** a multi-step agent takes a natural-language ops request, retrieves the right policies with **embedding vector search**, evaluates the clinician pool with **policy-derived deterministic rules**, returns ranked candidates with blockers/warnings, summarizes conflicts/escalations, and drafts **grounded** outreach messages.

Supporting intents (same capability surface): credential expiry sweep, policy lookup, conflict/escalation summary.

## Requirements coverage

| Requirement | How this repo covers it |
|---|---|
| **Agent workflow** — multi-step reasoning, tool calling, context management | Planner/executor in `backend/app/agent/workflow.py` + optional OpenAI **ReAct** tool calling. Session memory keeps facility/shift + recent turns. |
| **Tools** (≥2–3) | **6 tools**: `search_clinicians`, `get_facility_shift`, `retrieve_policies`, `evaluate_candidates`, `draft_outreach`, `summarize_ops_risks` (mocked JSON DB). |
| **Retrieval / context** | **Dense embedding vector search** (hash embeddings offline; optional OpenAI embeddings) + facility **context filtering** + **session memory**. TF-IDF only as retrieval fallback. |
| **Structured outputs** | Pydantic `AssistResponse`: candidates, citations, outreach, tool_trace, reliability. |
| **Reliability** | Request validation, tool error handling + single retry, LLM tenacity retries, deterministic fallback, eligibility computed in tools (not free-text), answer grounding check. |
| **Evaluation suite** | `POST /api/eval/run` checks tools, intent, and eligibility expectations |
| **Live tool streaming** | `POST /api/assist/stream` SSE events as tools execute |
| **Human-in-the-loop** | Outreach approve / edit / reject with audit trail |
| **Docs & tests** | Runnable backend+frontend, README, example workflows, pytest suite |

## Quick start

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Optional LLM + OpenAI embeddings:

```bash
cp .env.example .env
# OPENAI_API_KEY=sk-...
# EMBEDDING_PROVIDER=openai
```

Without an API key the deterministic planner + hash-embedding RAG still run fully offline.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173

### Tests

```bash
cd backend
source .venv/bin/activate
pytest -q
```

## Example workflows

See [`examples/workflows.md`](examples/workflows.md).

1. **Fill Bayview ICU night shift on Aug 14 — who is eligible and draft outreach**
2. **Which clinicians have credentials expiring within 14 days?**
3. **Compare candidates for Harborview Med-Surg day shift Aug 13**
4. **Summarize scheduling conflicts and escalations for Bayview ICU**
5. **What are Pacific ED credential requirements for agency staff?**

## Architecture

```
Coordinator query
   │
   ▼
FastAPI /api/assist  (Pydantic validation)
   │
   ▼
OpsAgent
   ├─ LLM ReAct tool-calling (if OPENAI_API_KEY)
   │    └─ on failure → deterministic planner fallback
   └─ Deterministic planner/executor (always available)
        │
        ├─ get_facility_shift        → facility + open shift (DB lookup)
        ├─ retrieve_policies         → embedding vector RAG + facility filter
        ├─ evaluate_candidates       → policy-rule extraction + scored eligibility
        ├─ search_clinicians         → expiry / pool filters
        ├─ summarize_ops_risks       → conflicts + incident escalations
        └─ draft_outreach            → grounded SMS/email
   │
   ▼
Structured AssistResponse → React ops console (answer, candidates, citations, outreach, tool trace)
```

Reference date for credential math is fixed at **2026-08-10** so examples stay stable.

## Design notes / tradeoffs

1. **Eligibility is computed in tools**, not free-form LLM text — critical for compliance decisions and hallucination mitigation.
2. **RAG drives decisions**: retrieved policy text is parsed into structured rules (`required`, `block_expired`, license-min-days, incident thresholds, TB checks) before scoring.
3. **Embeddings first**: primary retrieval is dense cosine search over policy embeddings. Hash embeddings keep the app offline-safe; set `EMBEDDING_PROVIDER=openai` for neural embeddings. TF-IDF is only a fallback if embedding search yields no hits.
4. **LLM is optional**. Without an API key, the deterministic planner still runs the full multi-step tool workflow.
5. **Session memory** stores last facility/shift and recent turn summaries for follow-ups (“summarize conflicts” after a Bayview ask).
6. **Reliability metadata** is returned on every response (`validation`, `retry`, `fallback`, `retrieval_backend`, grounding flags).

## API

`POST /api/assist`

```json
{
  "query": "Fill Bayview ICU night shift on Aug 14",
  "session_id": "optional-uuid"
}
```

`GET /api/health` — data counts, LLM configured flag, retrieval backend.
