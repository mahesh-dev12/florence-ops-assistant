from __future__ import annotations

from fastapi.testclient import TestClient

from app.agent.workflow import OpsAgent, _detect_intent
from app.main import app
from app.models.schemas import AssistRequest
from app.retrieval.rag import get_retriever
from app.tools.matching import extract_policy_rules
from app.tools.registry import run_tool


client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["clinicians"] == 8
    assert payload["retrieval_backend"] in {"hash_embeddings", "openai_embeddings"}


def test_embedding_retrieval_returns_bayview_icu_policy():
    retriever = get_retriever()
    hits = retriever.search(
        "Bayview ICU ACLS mandatory credentials expired not eligible",
        facility_id="FAC-2001",
        top_k=3,
    )
    assert hits
    assert hits[0].backend in {"hash_embeddings", "openai_embeddings", "tfidf_fallback"}
    titles = {hit.doc["title"] for hit in hits}
    assert any("ICU" in title for title in titles)


def test_policy_rules_extracted_from_rag_text():
    text = (
        "Bayview Medical Center ICU requires an active California RN license. "
        "Mandatory credentials: BLS, ACLS, and current COVID vaccination record. "
        "Clinicians with expired ACLS are not eligible for ICU posting."
    )
    rules = extract_policy_rules([text], "ICU")
    assert "ACLS" in rules.required_credentials
    assert "ACLS" in rules.block_expired


def test_bayview_icu_staffing_workflow():
    agent = OpsAgent()
    result = agent.run(
        AssistRequest(query="Fill Bayview ICU night shift on Aug 14 — who is eligible and draft outreach")
    )
    assert result.intent == "shift_staffing"
    assert result.facility_id == "FAC-2001"
    assert result.shift_id == "SH-7781"
    assert result.candidates
    assert any(c.eligible for c in result.candidates)
    assert any(not c.eligible for c in result.candidates)
    assert result.citations
    assert result.outreach
    tools = [t.tool for t in result.tool_trace]
    assert tools[:3] == ["get_facility_shift", "retrieve_policies", "evaluate_candidates"]
    assert "draft_outreach" in tools
    assert result.reliability.get("grounded") is True


def test_credential_expiry_workflow():
    result = OpsAgent().run(
        AssistRequest(query="Which clinicians have credentials expiring within 14 days?")
    )
    assert result.intent == "credential_expiry"
    assert "Jordan Blake" in result.answer
    assert result.tool_trace[0].tool == "search_clinicians"


def test_harborview_blocks_lpn_for_rn_shift():
    result = OpsAgent().run(
        AssistRequest(query="Compare candidates for Harborview Med-Surg day shift Aug 13")
    )
    alex = next(c for c in result.candidates if c.clinician_id == "CLN-1004")
    assert alex.eligible is False
    assert any("LPN" in b or "Role mismatch" in b for b in alex.blockers)


def test_ops_risk_summary_tool_and_intent():
    assert _detect_intent("Summarize scheduling conflicts and escalations for Bayview ICU") == "ops_risk_summary"
    result = run_tool("summarize_ops_risks", {"query": "Bayview ICU"})
    assert result["ok"] is True
    assert "conflicts" in result
    assert "escalations" in result


def test_assist_validation_rejects_blank_query():
    response = client.post("/api/assist", json={"query": "  "})
    assert response.status_code == 422


def test_session_memory_reuses_facility_context():
    agent = OpsAgent()
    first = agent.run(
        AssistRequest(query="Fill Bayview ICU night shift on Aug 14", session_id="sess-1")
    )
    assert first.facility_id == "FAC-2001"
    second = agent.run(
        AssistRequest(query="Summarize scheduling conflicts and escalations", session_id="sess-1")
    )
    assert second.facility_id == "FAC-2001"


def test_unknown_place_does_not_reuse_stale_session_facility():
    """Regression: 'Fill maryland' after Pacific must not keep showing Pacific results."""
    agent = OpsAgent()
    sid = "sess-stale-place"
    first = agent.run(
        AssistRequest(
            query="Who can cover Pacific Emergency Center ED evening shift on Aug 15? Draft outreach for the top fit",
            session_id=sid,
        )
    )
    assert first.facility_id == "FAC-2003"
    assert any(c.eligible for c in first.candidates)

    second = agent.run(AssistRequest(query="Fill maryland", session_id=sid))
    assert second.facility_id is None
    assert second.candidates == []
    assert "could not resolve" in second.answer.lower()
    assert second.intent == "shift_staffing"
