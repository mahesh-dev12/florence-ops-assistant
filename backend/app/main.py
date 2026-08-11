from __future__ import annotations

import asyncio
import json
import queue
import threading
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.agent.workflow import OpsAgent
from app.config import get_settings
from app.data.store import load_clinicians, load_facilities, load_policy_docs
from app.eval.harness import run_eval_suite
from app.models.schemas import (
    AssistRequest,
    AssistResponse,
    EvalSuiteResult,
    HealthResponse,
    OutreachDecisionRequest,
    OutreachRecord,
)
from app.outreach.store import OUTREACH_STORE
from app.retrieval.rag import get_retriever

settings = get_settings()
app = FastAPI(title=settings.app_name, version="1.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
agent = OpsAgent(settings)


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload)}\n\n"


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    retriever = get_retriever()
    return HealthResponse(
        status="ok",
        llm_configured=bool(settings.openai_api_key),
        reference_date=settings.reference_date,
        clinicians=len(load_clinicians()),
        facilities=len(load_facilities()),
        policy_docs=len(load_policy_docs()),
        retrieval_backend=retriever.backend,
    )


@app.get("/api/facilities")
def list_facilities():
    return load_facilities()


@app.get("/api/clinicians")
def list_clinicians():
    return load_clinicians()


@app.post("/api/assist", response_model=AssistResponse)
def assist(request: AssistRequest) -> AssistResponse:
    try:
        return agent.run(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Assistant failed: {exc}") from exc


@app.post("/api/assist/stream")
async def assist_stream(request: AssistRequest):
    """SSE stream: tool events as they execute, then final AssistResponse."""
    event_queue: queue.Queue[dict[str, Any] | None] = queue.Queue()

    def on_tool(trace) -> None:
        event_queue.put({"type": "tool", "trace": trace.model_dump()})

    def worker() -> None:
        try:
            event_queue.put({"type": "started", "query": request.query, "intent_hint": request.query[:80]})
            result = agent.run(request, on_tool=on_tool)
            event_queue.put({"type": "final", "result": result.model_dump()})
        except Exception as exc:  # noqa: BLE001
            event_queue.put({"type": "error", "message": str(exc)})
        finally:
            event_queue.put(None)

    threading.Thread(target=worker, daemon=True).start()

    async def event_generator():
        while True:
            item = await asyncio.to_thread(event_queue.get)
            if item is None:
                yield _sse({"type": "done"})
                break
            yield _sse(item)
            # Small delay so streamed tool steps are readable in the UI.
            await asyncio.sleep(0.35)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/eval/run", response_model=EvalSuiteResult)
def eval_run() -> EvalSuiteResult:
    return run_eval_suite(agent)


@app.get("/api/outreach", response_model=list[OutreachRecord])
def list_outreach(status: str | None = None):
    items = OUTREACH_STORE.list_all()
    if status:
        items = [item for item in items if item.approval_status == status]
    return items


@app.get("/api/outreach/summary")
def outreach_summary():
    return OUTREACH_STORE.summary()


@app.post("/api/outreach/{draft_id}/decide", response_model=OutreachRecord)
def decide_outreach(draft_id: str, request: OutreachDecisionRequest) -> OutreachRecord:
    try:
        return OUTREACH_STORE.decide(
            draft_id,
            action=request.action,
            body=request.body,
            reviewer=request.reviewer,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
