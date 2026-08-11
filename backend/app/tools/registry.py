from __future__ import annotations

import json
import time
from typing import Any, Callable

from app.data.store import (
    find_shift,
    get_clinician,
    get_facility,
    load_clinicians,
    load_facilities,
    resolve_facility_by_text,
)
from app.models.schemas import OutreachDraft, PolicyCitation
from app.retrieval.rag import get_retriever
from app.tools.matching import (
    credential_status,
    evaluate_clinician_for_shift,
    extract_policy_rules,
    reference_date,
)


ToolFn = Callable[..., dict[str, Any]]


def _ok(payload: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, **payload}


def _err(message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": False, "error": message, **extra}


def search_clinicians(
    specialty: str | None = None,
    role: str | None = None,
    state: str | None = None,
    available_on: str | None = None,
    expiring_within_days: int | None = None,
    include_expired: bool = True,
) -> dict[str, Any]:
    """Filter clinician pool by specialty/role/state/availability/credential risk."""
    as_of = reference_date()
    results = []
    for clinician in load_clinicians():
        if specialty and clinician.get("specialty", "").lower() != specialty.lower():
            continue
        if role and clinician.get("role", "").lower() != role.lower():
            continue
        if state and state not in clinician.get("states_licensed", []):
            continue
        if available_on and available_on not in clinician.get("availability", []):
            continue

        cred_statuses = [credential_status(c, as_of) for c in clinician.get("credentials", [])]
        expiring = [
            c
            for c in cred_statuses
            if c["risk"] in {"expired", "high", "medium"}
            and (include_expired or c["risk"] != "expired")
            and (expiring_within_days is None or c["days_remaining"] <= expiring_within_days)
        ]
        if expiring_within_days is not None and not expiring:
            continue

        results.append(
            {
                "id": clinician["id"],
                "name": clinician["name"],
                "role": clinician["role"],
                "specialty": clinician["specialty"],
                "states_licensed": clinician.get("states_licensed", []),
                "availability": clinician.get("availability", []),
                "preferred_shift": clinician.get("preferred_shift"),
                "rating": clinician.get("rating"),
                "incidents_last_12mo": clinician.get("incidents_last_12mo", 0),
                "credential_alerts": expiring,
                "notes": clinician.get("notes"),
            }
        )

    results.sort(key=lambda row: (-len(row["credential_alerts"]), -row.get("rating", 0)))
    return _ok({"count": len(results), "clinicians": results[:20]})


def get_facility_shift(facility_id: str | None = None, shift_id: str | None = None, query: str | None = None) -> dict[str, Any]:
    """Look up a facility and open shift need.

    Prefer resolving from free-text query when possible so a new place name
    is not overridden by a stale facility_id from session memory.
    """
    facility = None
    if query:
        facility = resolve_facility_by_text(query)
    if not facility and facility_id:
        facility = get_facility(facility_id)

    if not facility and shift_id:
        found = find_shift(shift_id=shift_id)
        if found:
            return _ok({"facility": found["facility"], "shift": found["shift"]})

    if not facility:
        catalog = [
            {
                "id": f["id"],
                "name": f["name"],
                "unit": f["unit"],
                "state": f["state"],
                "open_shifts": [s["shift_id"] for s in f.get("shift_needs", [])],
            }
            for f in load_facilities()
        ]
        return _err(
            "Facility not found. Provide facility_id or a clearer facility name "
            "(Bayview ICU, Harborview Med-Surg, Pacific ED).",
            catalog=catalog,
        )

    shift = None
    # Only apply shift_id when it belongs to the resolved facility.
    if shift_id:
        shift = next((s for s in facility.get("shift_needs", []) if s["shift_id"] == shift_id), None)
    if not shift and facility.get("shift_needs"):
        shift = facility["shift_needs"][0]

    if not shift:
        return _err("No open shifts for facility", facility=facility)

    return _ok({"facility": facility, "shift": shift})


def retrieve_policies(query: str, facility_id: str | None = None, top_k: int = 3) -> dict[str, Any]:
    """Retrieve relevant credentialing/ops policy snippets via embedding vector search (RAG)."""
    if not query or len(query.strip()) < 2:
        return _err("retrieve_policies requires a non-empty query")

    retriever = get_retriever()
    hits = retriever.search(query, facility_id=facility_id, top_k=top_k)
    citations = [
        PolicyCitation(
            doc_id=hit.doc["id"],
            title=hit.doc["title"],
            facility_name=hit.doc.get("facility_name"),
            score=hit.score,
            snippet=hit.snippet,
        ).model_dump()
        for hit in hits
    ]
    return _ok(
        {
            "count": len(citations),
            "citations": citations,
            "policy_texts": [hit.doc.get("text", "") for hit in hits],
            "retrieval_backend": hits[0].backend if hits else retriever.backend,
            "context_filtering": {"facility_id": facility_id, "top_k": top_k},
        }
    )


def summarize_ops_risks(
    facility_id: str | None = None,
    shift_id: str | None = None,
    query: str | None = None,
) -> dict[str, Any]:
    """Summarize scheduling conflicts, credential blockers, and escalation-worthy incidents."""
    facility_result = get_facility_shift(facility_id=facility_id, shift_id=shift_id, query=query)
    if not facility_result.get("ok"):
        return facility_result

    facility = facility_result["facility"]
    shift = facility_result["shift"]
    policy_result = retrieve_policies(
        query=f"{facility['name']} {facility['unit']} credential requirements incidents escalation",
        facility_id=facility["id"],
        top_k=3,
    )
    policy_texts = policy_result.get("policy_texts", []) if policy_result.get("ok") else []
    eval_result = evaluate_candidates(
        facility_id=facility["id"],
        shift_id=shift["shift_id"],
        policy_hints=policy_texts,
    )
    if not eval_result.get("ok"):
        return eval_result

    candidates = eval_result.get("candidates", [])
    conflicts = []
    escalations = []
    for row in candidates:
        if not row.get("eligible"):
            conflicts.append(
                {
                    "clinician_id": row["clinician_id"],
                    "name": row["name"],
                    "type": "placement_blocker",
                    "details": row.get("blockers", [])[:3],
                }
            )
        if any("incident" in b.lower() for b in row.get("blockers", [])):
            escalations.append(
                {
                    "clinician_id": row["clinician_id"],
                    "name": row["name"],
                    "reason": "; ".join(row.get("blockers", [])),
                    "severity": "manager_review",
                }
            )
        for warning in row.get("warnings", []):
            if "incident" in warning.lower():
                escalations.append(
                    {
                        "clinician_id": row["clinician_id"],
                        "name": row["name"],
                        "reason": warning,
                        "severity": "disclose_to_charge_nurse",
                    }
                )

    summary = (
        f"{facility['name']} {facility['unit']} {shift['date']} {shift['shift']}: "
        f"{eval_result.get('eligible_count', 0)} eligible, "
        f"{len(conflicts)} scheduling/credential conflicts, "
        f"{len(escalations)} escalation items."
    )
    return _ok(
        {
            "summary": summary,
            "facility_id": facility["id"],
            "shift_id": shift["shift_id"],
            "conflicts": conflicts[:10],
            "escalations": escalations[:10],
            "eligible_count": eval_result.get("eligible_count", 0),
            "blocked_count": eval_result.get("blocked_count", 0),
        }
    )


def evaluate_candidates(
    facility_id: str,
    shift_id: str | None = None,
    clinician_ids: list[str] | None = None,
    policy_hints: list[str] | None = None,
) -> dict[str, Any]:
    """Score clinicians against a facility shift using deterministic eligibility rules."""
    found = find_shift(facility_id=facility_id, shift_id=shift_id)
    if not found:
        return _err("Unknown facility/shift combination", facility_id=facility_id, shift_id=shift_id)

    facility = found["facility"]
    shift = found["shift"]
    pool = load_clinicians()
    if clinician_ids:
        id_set = set(clinician_ids)
        pool = [c for c in pool if c["id"] in id_set]

    matches = [
        evaluate_clinician_for_shift(c, facility, shift, policy_hints=policy_hints).model_dump()
        for c in pool
    ]
    matches.sort(key=lambda m: (not m["eligible"], -m["score"]))
    eligible = [m for m in matches if m["eligible"]]
    blocked = [m for m in matches if not m["eligible"]]
    rules = extract_policy_rules(policy_hints, facility.get("unit", ""))
    return _ok(
        {
            "facility_id": facility["id"],
            "shift_id": shift["shift_id"],
            "eligible_count": len(eligible),
            "blocked_count": len(blocked),
            "candidates": matches[:12],
            "top_eligible": eligible[:5],
            "policy_rules_applied": sorted(rules.applied_from),
            "required_credentials": sorted(rules.required_credentials),
        }
    )


def draft_outreach(
    clinician_id: str,
    facility_id: str,
    shift_id: str | None = None,
    missing_asks: list[str] | None = None,
    channel: str = "sms",
) -> dict[str, Any]:
    """Draft grounded outreach from known facility/clinician facts only."""
    clinician = get_clinician(clinician_id)
    found = find_shift(facility_id=facility_id, shift_id=shift_id)
    if not clinician:
        return _err(f"Unknown clinician_id: {clinician_id}")
    if not found:
        return _err("Unknown facility/shift for outreach")

    facility = found["facility"]
    shift = found["shift"]
    asks = missing_asks or []
    ask_line = ""
    if asks:
        ask_line = " Please confirm: " + "; ".join(asks) + "."

    body = (
        f"Hi {clinician['name'].split()[0]}, we have an open {shift['shift']} "
        f"{facility['unit']} shift at {facility['name']} on {shift['date']}. "
        f"Your {clinician['specialty']} background looks like a fit.{ask_line} "
        f"Can you reply within 2 hours if available?"
    )
    subject = None
    if channel == "email":
        subject = f"{facility['name']} {facility['unit']} {shift['date']} {shift['shift']} coverage"

    grounded = [
        f"facility={facility['name']}",
        f"unit={facility['unit']}",
        f"date={shift['date']}",
        f"shift={shift['shift']}",
        f"clinician={clinician['name']}",
        f"specialty={clinician['specialty']}",
    ] + [f"ask={a}" for a in asks]

    draft = OutreachDraft(
        clinician_id=clinician_id,
        clinician_name=clinician["name"],
        channel="email" if channel == "email" else "sms",
        subject=subject,
        body=body,
        grounded_facts=grounded,
    )
    return _ok({"draft": draft.model_dump()})


TOOL_SPECS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_clinicians",
            "description": "Search clinicians by specialty, role, state license, availability, or credential expiry risk.",
            "parameters": {
                "type": "object",
                "properties": {
                    "specialty": {"type": "string"},
                    "role": {"type": "string"},
                    "state": {"type": "string"},
                    "available_on": {"type": "string", "description": "YYYY-MM-DD"},
                    "expiring_within_days": {"type": "integer"},
                    "include_expired": {"type": "boolean"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_facility_shift",
            "description": "Resolve a facility and its open shift need from ids or free text.",
            "parameters": {
                "type": "object",
                "properties": {
                    "facility_id": {"type": "string"},
                    "shift_id": {"type": "string"},
                    "query": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "retrieve_policies",
            "description": "Retrieve facility credentialing and ops policy snippets for context.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "facility_id": {"type": "string"},
                    "top_k": {"type": "integer"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "evaluate_candidates",
            "description": "Deterministically score clinicians against a facility shift with blockers and warnings.",
            "parameters": {
                "type": "object",
                "properties": {
                    "facility_id": {"type": "string"},
                    "shift_id": {"type": "string"},
                    "clinician_ids": {"type": "array", "items": {"type": "string"}},
                    "policy_hints": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["facility_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "draft_outreach",
            "description": "Draft a grounded SMS/email outreach message for a candidate.",
            "parameters": {
                "type": "object",
                "properties": {
                    "clinician_id": {"type": "string"},
                    "facility_id": {"type": "string"},
                    "shift_id": {"type": "string"},
                    "missing_asks": {"type": "array", "items": {"type": "string"}},
                    "channel": {"type": "string", "enum": ["sms", "email"]},
                },
                "required": ["clinician_id", "facility_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "summarize_ops_risks",
            "description": "Summarize scheduling conflicts, credential blockers, and incident escalations for a shift.",
            "parameters": {
                "type": "object",
                "properties": {
                    "facility_id": {"type": "string"},
                    "shift_id": {"type": "string"},
                    "query": {"type": "string"},
                },
            },
        },
    },
]


TOOLS: dict[str, ToolFn] = {
    "search_clinicians": search_clinicians,
    "get_facility_shift": get_facility_shift,
    "retrieve_policies": retrieve_policies,
    "evaluate_candidates": evaluate_candidates,
    "draft_outreach": draft_outreach,
    "summarize_ops_risks": summarize_ops_risks,
}


def run_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Execute a named tool with validation and latency timing."""
    arguments = arguments or {}
    fn = TOOLS.get(name)
    if not fn:
        return _err(f"Unknown tool: {name}")

    started = time.perf_counter()
    try:
        # Filter unexpected keys for resilience against LLM schema drift.
        import inspect

        sig = inspect.signature(fn)
        accepted = {k: v for k, v in arguments.items() if k in sig.parameters}
        result = fn(**accepted)
    except TypeError as exc:
        result = _err(f"Invalid arguments for {name}: {exc}")
    except Exception as exc:  # noqa: BLE001 - surfaced to agent for retry/fallback
        result = _err(f"Tool {name} failed: {exc}")

    result["_meta"] = {
        "tool": name,
        "arguments": arguments,
        "latency_ms": int((time.perf_counter() - started) * 1000),
    }
    return result


def summarize_tool_result(name: str, result: dict[str, Any]) -> str:
    if not result.get("ok"):
        return f"{name} error: {result.get('error', 'unknown')}"
    if name == "search_clinicians":
        return f"Found {result.get('count', 0)} clinicians"
    if name == "get_facility_shift":
        facility = result.get("facility", {})
        shift = result.get("shift", {})
        return f"{facility.get('name')} / {shift.get('shift_id')} {shift.get('date')} {shift.get('shift')}"
    if name == "retrieve_policies":
        return f"Retrieved {result.get('count', 0)} policy snippets"
    if name == "evaluate_candidates":
        return (
            f"Eligible {result.get('eligible_count', 0)}, "
            f"blocked {result.get('blocked_count', 0)}"
        )
    if name == "draft_outreach":
        draft = result.get("draft", {})
        return f"Drafted outreach for {draft.get('clinician_name')}"
    if name == "summarize_ops_risks":
        return result.get("summary", "Ops risk summary generated")
    return json.dumps({k: v for k, v in result.items() if k != "_meta"})[:240]
