from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class RiskLevel(str, Enum):
    none = "none"
    low = "low"
    medium = "medium"
    high = "high"
    blocked = "blocked"


class AssistRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=2000)
    facility_id: str | None = None
    shift_id: str | None = None
    session_id: str | None = None

    @field_validator("query")
    @classmethod
    def strip_query(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Query must contain at least 3 non-whitespace characters")
        return cleaned


class ToolCallTrace(BaseModel):
    step: int
    tool: str
    arguments: dict[str, Any]
    result_summary: str
    ok: bool = True
    latency_ms: int = 0


class CandidateMatch(BaseModel):
    clinician_id: str
    name: str
    role: str
    specialty: str
    score: float = Field(..., ge=0, le=100)
    risk: RiskLevel
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    eligible: bool
    credential_risks: list[str] = Field(default_factory=list)


class OutreachDraft(BaseModel):
    draft_id: str | None = None
    clinician_id: str
    clinician_name: str
    channel: Literal["sms", "email"] = "sms"
    subject: str | None = None
    body: str
    grounded_facts: list[str] = Field(default_factory=list)
    approval_status: Literal["pending", "approved", "rejected", "edited"] = "pending"


class OutreachRecord(BaseModel):
    draft_id: str
    clinician_id: str
    clinician_name: str
    channel: Literal["sms", "email"] = "sms"
    subject: str | None = None
    body: str
    grounded_facts: list[str] = Field(default_factory=list)
    approval_status: Literal["pending", "approved", "rejected", "edited"] = "pending"
    session_id: str | None = None
    facility_id: str | None = None
    shift_id: str | None = None
    source_query: str | None = None
    reviewed_by: str | None = None
    audit_note: str | None = None
    created_at: str
    updated_at: str


class OutreachDecisionRequest(BaseModel):
    action: Literal["approve", "reject", "edit"]
    body: str | None = None
    reviewer: str = "ops_coordinator"


class EvalCaseResult(BaseModel):
    id: str
    name: str
    passed: bool
    score: float
    latency_ms: int
    intent: str
    tools: list[str] = Field(default_factory=list)
    checks: dict[str, bool] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)


class EvalSuiteResult(BaseModel):
    total: int
    passed: int
    failed: int
    pass_rate: float
    latency_ms: int
    cases: list[EvalCaseResult] = Field(default_factory=list)


class PolicyCitation(BaseModel):
    doc_id: str
    title: str
    facility_name: str | None = None
    score: float
    snippet: str


class AssistResponse(BaseModel):
    answer: str
    intent: str
    facility_id: str | None = None
    shift_id: str | None = None
    candidates: list[CandidateMatch] = Field(default_factory=list)
    outreach: list[OutreachDraft] = Field(default_factory=list)
    citations: list[PolicyCitation] = Field(default_factory=list)
    tool_trace: list[ToolCallTrace] = Field(default_factory=list)
    reliability: dict[str, Any] = Field(default_factory=dict)
    mode: Literal["llm", "deterministic"] = "deterministic"


class HealthResponse(BaseModel):
    status: str
    llm_configured: bool
    reference_date: str
    clinicians: int
    facilities: int
    policy_docs: int
    retrieval_backend: str = "hash_embeddings"
