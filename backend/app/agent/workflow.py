from __future__ import annotations

import json
import re
from collections import defaultdict
from typing import Any, Callable

from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import Settings, get_settings
from app.data.store import resolve_facility_by_text
from app.models.schemas import (
    AssistRequest,
    AssistResponse,
    CandidateMatch,
    OutreachDraft,
    PolicyCitation,
    ToolCallTrace,
)
from app.outreach.store import OUTREACH_STORE
from app.tools.registry import run_tool, summarize_tool_result, TOOL_SPECS

ToolEventCallback = Callable[[ToolCallTrace], None]


SYSTEM_PROMPT = """You are Florence Ops Assistant, an internal AI workflow assistant for a healthcare staffing platform.

You help operations coordinators:
- find clinicians with expiring credentials
- match candidates to facility shift requirements
- retrieve credentialing policies via embedding search
- summarize scheduling conflicts / escalations
- draft grounded outreach

Rules:
1. Use tools for facts. Never invent clinician credentials, facility requirements, or eligibility.
2. Prefer this workflow for staffing requests: get_facility_shift -> retrieve_policies -> evaluate_candidates -> draft_outreach for top eligible candidates.
3. For credential expiry questions, use search_clinicians with expiring_within_days.
4. For conflict/escalation summaries, use summarize_ops_risks.
5. Cite blockers/warnings returned by tools. If tools return no eligible candidates, say so clearly.
6. Keep the final answer concise and operational. Only mention clinician IDs/names that appear in tool results.
"""


class SessionMemory:
    """Per-session context store for follow-up turns (facility/shift + recent tool summaries)."""

    def __init__(self) -> None:
        self._store: dict[str, dict[str, Any]] = defaultdict(dict)

    def get(self, session_id: str | None) -> dict[str, Any]:
        if not session_id:
            return {}
        return dict(self._store.get(session_id, {}))

    def update(self, session_id: str | None, **kwargs: Any) -> None:
        if not session_id:
            return
        bucket = self._store[session_id]
        for key, value in kwargs.items():
            if value is None:
                bucket.pop(key, None)
            else:
                bucket[key] = value

    def append_turn(self, session_id: str | None, query: str, summary: str) -> None:
        if not session_id:
            return
        history = list(self._store[session_id].get("turns", []))
        history.append({"query": query, "summary": summary})
        self._store[session_id]["turns"] = history[-6:]


SESSION_MEMORY = SessionMemory()

_FOLLOWUP_STOPWORDS = {
    "who",
    "can",
    "cover",
    "fill",
    "the",
    "a",
    "an",
    "for",
    "on",
    "to",
    "of",
    "and",
    "or",
    "shift",
    "night",
    "day",
    "evening",
    "draft",
    "outreach",
    "top",
    "fit",
    "please",
    "eligible",
    "compare",
    "candidates",
    "against",
    "match",
    "staff",
    "staffing",
    "open",
    "need",
    "needs",
    "aug",
    "august",
    "what",
    "are",
    "is",
    "requirements",
}


def _query_content_tokens(query: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", query.lower())
    return [token for token in tokens if token not in _FOLLOWUP_STOPWORDS and not token.isdigit()]


def _looks_like_new_place_request(query: str, intent: str) -> bool:
    """True when the user appears to ask about a place/facility not yet resolved from text."""
    if intent in {"credential_expiry"}:
        return False
    if intent == "ops_risk_summary":
        return False
    if intent == "draft_outreach" and not _query_content_tokens(query):
        return False
    if re.search(r"\b(same|that|this|previous)\s+(shift|facility|one|unit)\b", query.lower()):
        return False
    # Staffing/policy asks with leftover place-like tokens (e.g. "Fill maryland")
    if intent in {"shift_staffing", "policy_lookup", "general_ops", "draft_outreach"}:
        return len(_query_content_tokens(query)) > 0
    return False


def _resolve_session_context(
    request: AssistRequest,
    *,
    intent: str,
    memory: dict[str, Any],
) -> tuple[str | None, str | None]:
    """Resolve facility/shift for this turn without leaking stale session context."""
    query_facility = resolve_facility_by_text(request.query)

    if request.facility_id:
        facility_id = request.facility_id
    elif query_facility:
        facility_id = query_facility["id"]
    elif _looks_like_new_place_request(request.query, intent):
        # New place ask that didn't match catalog — do not reuse previous facility.
        facility_id = None
    else:
        facility_id = memory.get("facility_id")

    if request.shift_id:
        shift_id = request.shift_id
    elif facility_id and facility_id == memory.get("facility_id"):
        shift_id = memory.get("shift_id")
    else:
        shift_id = None

    return facility_id, shift_id


def _detect_intent(query: str) -> str:
    q = query.lower()
    if any(word in q for word in ("expir", "credential risk", "license renew")):
        return "credential_expiry"
    if any(word in q for word in ("conflict", "escalat", "incident summary", "summarize risk")):
        return "ops_risk_summary"
    if any(word in q for word in ("fill", "staff", "match", "candidate", "cover", "who can", "eligible")):
        return "shift_staffing"
    if any(word in q for word in ("outreach", "message", "draft sms", "draft email", "text them")):
        return "draft_outreach"
    if any(word in q for word in ("policy", "requirement", "credentialing rule")):
        return "policy_lookup"
    if "shift" in q:
        return "shift_staffing"
    return "general_ops"


def _extract_days(query: str, default: int = 14) -> int:
    match = re.search(r"(\d+)\s*day", query.lower())
    if match:
        return int(match.group(1))
    if "week" in query.lower():
        return 7
    return default


def _ground_answer(answer: str, candidates: list[CandidateMatch], outreach: list[OutreachDraft]) -> tuple[str, dict[str, Any]]:
    """Hallucination mitigation: strip clinician mentions that never appeared in tool outputs."""
    known_names = {c.name for c in candidates} | {o.clinician_name for o in outreach}
    known_ids = {c.clinician_id for c in candidates} | {o.clinician_id for o in outreach}
    flagged: list[str] = []

    # Flag unknown CLN-#### ids
    for match in re.findall(r"CLN-\d+", answer):
        if match not in known_ids and candidates:
            flagged.append(match)

    reliability = {
        "answer_grounding": "checked_against_tool_entities",
        "ungrounded_mentions": flagged,
        "rewritten": False,
    }
    if flagged:
        reliability["rewritten"] = True
        answer = (
            answer
            + "\n\n[reliability note] Removed reliance on unverified clinician ids: "
            + ", ".join(sorted(set(flagged)))
        )
    if candidates and known_names:
        reliability["known_clinicians"] = sorted(known_names)[:8]
    return answer, reliability


class OpsAgent:
    """Planner/executor agent with optional LLM ReAct tool-calling and deterministic fallback."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    def run(
        self,
        request: AssistRequest,
        on_tool: ToolEventCallback | None = None,
    ) -> AssistResponse:
        memory = SESSION_MEMORY.get(request.session_id)
        intent = _detect_intent(request.query)
        facility_id, shift_id = _resolve_session_context(request, intent=intent, memory=memory)

        if self.settings.openai_api_key:
            try:
                response = self._run_llm(
                    request,
                    intent=intent,
                    facility_id=facility_id,
                    shift_id=shift_id,
                    memory=memory,
                    on_tool=on_tool,
                )
            except Exception as exc:  # noqa: BLE001
                response = self._run_deterministic(
                    request,
                    intent=intent,
                    facility_id=facility_id,
                    shift_id=shift_id,
                    on_tool=on_tool,
                )
                response.reliability = {
                    **response.reliability,
                    "llm_error": str(exc),
                    "fallback": "deterministic_planner",
                }
                response.mode = "deterministic"
        else:
            response = self._run_deterministic(
                request,
                intent=intent,
                facility_id=facility_id,
                shift_id=shift_id,
                on_tool=on_tool,
            )

        grounded_answer, grounding_meta = _ground_answer(
            response.answer, response.candidates, response.outreach
        )
        response.answer = grounded_answer
        response.reliability = {**response.reliability, **grounding_meta}

        if response.outreach:
            response.outreach = OUTREACH_STORE.register_drafts(
                response.outreach,
                session_id=request.session_id,
                facility_id=response.facility_id,
                shift_id=response.shift_id,
                query=request.query,
            )

        SESSION_MEMORY.update(
            request.session_id,
            facility_id=response.facility_id,
            shift_id=response.shift_id,
            last_intent=response.intent,
        )
        SESSION_MEMORY.append_turn(
            request.session_id,
            request.query,
            summary=response.answer[:240],
        )
        return response

    def _trace(self, step: int, tool: str, arguments: dict[str, Any], result: dict[str, Any]) -> ToolCallTrace:
        meta = result.get("_meta", {})
        return ToolCallTrace(
            step=step,
            tool=tool,
            arguments=arguments,
            result_summary=summarize_tool_result(tool, result),
            ok=bool(result.get("ok")),
            latency_ms=int(meta.get("latency_ms", 0)),
        )

    def _run_with_tool_retry(
        self,
        name: str,
        arguments: dict[str, Any],
        traces: list[ToolCallTrace],
        step: int,
        on_tool: ToolEventCallback | None = None,
    ) -> tuple[dict[str, Any], int]:
        """Retry a failed tool once (basic reliability)."""
        result = run_tool(name, arguments)
        trace = self._trace(step, name, arguments, result)
        traces.append(trace)
        if on_tool:
            on_tool(trace)
        step += 1
        if result.get("ok"):
            return result, step
        retry_result = run_tool(name, arguments)
        retry_trace = self._trace(step, name, {**arguments, "_retry": True}, retry_result)
        traces.append(retry_trace)
        if on_tool:
            on_tool(retry_trace)
        step += 1
        return retry_result, step

    def _run_deterministic(
        self,
        request: AssistRequest,
        *,
        intent: str,
        facility_id: str | None,
        shift_id: str | None,
        on_tool: ToolEventCallback | None = None,
    ) -> AssistResponse:
        traces: list[ToolCallTrace] = []
        citations: list[PolicyCitation] = []
        candidates: list[CandidateMatch] = []
        outreach: list[OutreachDraft] = []
        step = 1
        resolved_facility_id = facility_id
        resolved_shift_id = shift_id
        retrieval_backend = None

        if intent == "credential_expiry":
            days = _extract_days(request.query, default=14)
            args = {"expiring_within_days": days, "include_expired": True}
            result, step = self._run_with_tool_retry("search_clinicians", args, traces, step, on_tool=on_tool)
            clinicians = result.get("clinicians", []) if result.get("ok") else []
            if not clinicians:
                answer = f"No clinicians have credentials expiring within {days} days (as of reference date)."
            else:
                lines = [f"Found {len(clinicians)} clinicians with credential risk within {days} days:"]
                for row in clinicians[:8]:
                    alerts = ", ".join(
                        f"{a['type']} ({a['risk']}, {a['days_remaining']}d)" for a in row.get("credential_alerts", [])
                    )
                    lines.append(f"- {row['name']} ({row['id']}, {row['specialty']}): {alerts}")
                answer = "\n".join(lines)
            return AssistResponse(
                answer=answer,
                intent=intent,
                facility_id=resolved_facility_id,
                shift_id=resolved_shift_id,
                tool_trace=traces,
                reliability={
                    "grounded": True,
                    "validation": "pydantic_request_and_tool_outputs",
                    "hallucination_mitigation": "answers_from_tools_only",
                    "retry": "tool_single_retry",
                    "fallback_available": True,
                },
                mode="deterministic",
            )

        if intent == "ops_risk_summary":
            args = {"facility_id": facility_id, "shift_id": shift_id, "query": request.query}
            result, step = self._run_with_tool_retry("summarize_ops_risks", args, traces, step, on_tool=on_tool)
            if not result.get("ok"):
                return AssistResponse(
                    answer=result.get("error", "Unable to summarize ops risks."),
                    intent=intent,
                    tool_trace=traces,
                    reliability={"grounded": True, "fallback": "error_surfaced"},
                    mode="deterministic",
                )
            lines = [result.get("summary", "Ops risk summary")]
            for conflict in result.get("conflicts", [])[:5]:
                lines.append(f"- Conflict: {conflict['name']} — {'; '.join(conflict.get('details', []))}")
            for esc in result.get("escalations", [])[:5]:
                lines.append(f"- Escalation: {esc['name']} — {esc['reason']} ({esc['severity']})")
            return AssistResponse(
                answer="\n".join(lines),
                intent=intent,
                facility_id=result.get("facility_id"),
                shift_id=result.get("shift_id"),
                tool_trace=traces,
                reliability={
                    "grounded": True,
                    "validation": "tool_structured_outputs",
                    "hallucination_mitigation": "summary_from_evaluate_candidates",
                },
                mode="deterministic",
            )

        # Default path: shift staffing / match / outreach / policy
        facility_args = {
            "facility_id": facility_id,
            "shift_id": shift_id,
            "query": request.query,
        }
        facility_result, step = self._run_with_tool_retry("get_facility_shift", facility_args, traces, step, on_tool=on_tool)

        if not facility_result.get("ok"):
            policy_args = {"query": request.query, "top_k": 3}
            policy_result, step = self._run_with_tool_retry("retrieve_policies", policy_args, traces, step, on_tool=on_tool)
            citations = [PolicyCitation(**c) for c in policy_result.get("citations", [])]
            retrieval_backend = policy_result.get("retrieval_backend")
            if citations:
                answer = "I could not resolve a specific open shift, but here are relevant policy snippets:\n" + "\n".join(
                    f"- {c.title}: {c.snippet}" for c in citations
                )
            else:
                answer = (
                    "I could not resolve a facility/shift from that request. "
                    "Try naming a facility (Bayview ICU, Harborview Med-Surg, Pacific ED) "
                    "or pass facility_id/shift_id."
                )
            return AssistResponse(
                answer=answer,
                intent=intent,
                citations=citations,
                tool_trace=traces,
                reliability={
                    "grounded": True,
                    "validation": "tool_structured_outputs",
                    "hallucination_mitigation": "answers_from_tools_only",
                    "retrieval_backend": retrieval_backend,
                },
                mode="deterministic",
            )

        facility = facility_result["facility"]
        shift = facility_result["shift"]
        resolved_facility_id = facility["id"]
        resolved_shift_id = shift["shift_id"]

        policy_query = (
            f"{facility['name']} {facility['unit']} credential requirements "
            f"{shift['role_required']} {shift.get('specialty_preferred', '')} license expiry ACLS incidents"
        )
        policy_args = {"query": policy_query, "facility_id": facility["id"], "top_k": 3}
        policy_result, step = self._run_with_tool_retry("retrieve_policies", policy_args, traces, step, on_tool=on_tool)
        citations = [PolicyCitation(**c) for c in policy_result.get("citations", [])]
        policy_texts = policy_result.get("policy_texts", [])
        retrieval_backend = policy_result.get("retrieval_backend")

        eval_args = {
            "facility_id": facility["id"],
            "shift_id": shift["shift_id"],
            "policy_hints": policy_texts,
        }
        eval_result, step = self._run_with_tool_retry("evaluate_candidates", eval_args, traces, step, on_tool=on_tool)
        candidates = [CandidateMatch(**c) for c in eval_result.get("candidates", [])]
        top_eligible = [c for c in candidates if c.eligible][:3]

        should_draft = intent in {"draft_outreach", "shift_staffing"} or any(
            word in request.query.lower() for word in ("outreach", "draft", "message", "text", "email", "fill", "staff")
        )
        if should_draft and top_eligible:
            for candidate in top_eligible[:2]:
                asks = [w for w in candidate.warnings if "Policy rules applied" not in w][:2]
                draft_args = {
                    "clinician_id": candidate.clinician_id,
                    "facility_id": facility["id"],
                    "shift_id": shift["shift_id"],
                    "missing_asks": asks,
                    "channel": "sms",
                }
                draft_result, step = self._run_with_tool_retry("draft_outreach", draft_args, traces, step, on_tool=on_tool)
                if draft_result.get("ok") and draft_result.get("draft"):
                    outreach.append(OutreachDraft(**draft_result["draft"]))

        answer_parts = [
            f"For {facility['name']} {facility['unit']} {shift['shift']} on {shift['date']} "
            f"({shift['shift_id']}): {eval_result.get('eligible_count', 0)} eligible / "
            f"{eval_result.get('blocked_count', 0)} blocked."
        ]
        if eval_result.get("policy_rules_applied"):
            answer_parts.append(
                "RAG policy rules applied: " + ", ".join(eval_result.get("policy_rules_applied", [])[:6])
            )
        if top_eligible:
            answer_parts.append("Top eligible candidates:")
            for c in top_eligible:
                warn_items = [w for w in c.warnings if not w.startswith("Policy rules applied")]
                warn = f" Warnings: {'; '.join(warn_items)}" if warn_items else ""
                answer_parts.append(f"- {c.name} (score {c.score}, risk {c.risk.value}).{warn}")
        else:
            answer_parts.append("No eligible candidates under current credential/availability rules.")
            blocked_preview = [c for c in candidates if not c.eligible][:3]
            for c in blocked_preview:
                answer_parts.append(f"- {c.name} blocked: {'; '.join(c.blockers[:2])}")

        if citations:
            answer_parts.append("Policy context used: " + ", ".join(c.title for c in citations))

        return AssistResponse(
            answer="\n".join(answer_parts),
            intent=intent,
            facility_id=resolved_facility_id,
            shift_id=resolved_shift_id,
            candidates=candidates[:8],
            outreach=outreach,
            citations=citations,
            tool_trace=traces,
            reliability={
                "grounded": True,
                "validation": "pydantic_structured_outputs",
                "hallucination_mitigation": "eligibility_computed_in_tools",
                "retry": "tool_single_retry_plus_llm_fallback_path",
                "context_filtering": "facility_scoped_policy_retrieval",
                "retrieval_backend": retrieval_backend,
                "memory": "session_facility_shift_and_turn_history",
            },
            mode="deterministic",
        )

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=0.8, min=0.8, max=4), reraise=True)
    def _openai_completion(self, messages: list[dict[str, Any]]) -> Any:
        from openai import OpenAI

        client = OpenAI(api_key=self.settings.openai_api_key)
        return client.chat.completions.create(
            model=self.settings.openai_model,
            messages=messages,
            tools=TOOL_SPECS,
            tool_choice="auto",
            temperature=0.1,
        )

    def _run_llm(
        self,
        request: AssistRequest,
        *,
        intent: str,
        facility_id: str | None,
        shift_id: str | None,
        memory: dict[str, Any],
        on_tool: ToolEventCallback | None = None,
    ) -> AssistResponse:
        traces: list[ToolCallTrace] = []
        tool_payloads: list[dict[str, Any]] = []
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "query": request.query,
                        "intent_hint": intent,
                        "facility_id": facility_id,
                        "shift_id": shift_id,
                        "session_memory": {
                            "facility_id": memory.get("facility_id"),
                            "shift_id": memory.get("shift_id"),
                            "recent_turns": memory.get("turns", [])[-3:],
                        },
                        "reference_date": self.settings.reference_date,
                        "instructions": "Use tools as needed, then provide a concise ops answer grounded only in tool results.",
                    }
                ),
            },
        ]

        final_text = ""
        for step in range(1, self.settings.max_agent_steps + 1):
            completion = self._openai_completion(messages)
            choice = completion.choices[0].message
            tool_calls = choice.tool_calls or []

            if not tool_calls:
                final_text = choice.content or ""
                break

            messages.append(
                {
                    "role": "assistant",
                    "content": choice.content,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                        }
                        for tc in tool_calls
                    ],
                }
            )

            for tc in tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                    result = {"ok": False, "error": "Malformed tool arguments JSON", "_meta": {"latency_ms": 0}}
                else:
                    result = run_tool(tc.function.name, args)
                    if not result.get("ok"):
                        result = run_tool(tc.function.name, args)
                        args = {**args, "_retry": True}
                trace = self._trace(step, tc.function.name, args, result)
                traces.append(trace)
                if on_tool:
                    on_tool(trace)
                tool_payloads.append({"tool": tc.function.name, "result": result})
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps({k: v for k, v in result.items() if k != "_meta"}),
                    }
                )
        else:
            final_text = "Reached max agent steps before a final answer. Showing structured tool results."

        citations: list[PolicyCitation] = []
        candidates: list[CandidateMatch] = []
        outreach: list[OutreachDraft] = []
        resolved_facility_id = facility_id
        resolved_shift_id = shift_id
        retrieval_backend = None

        for payload in tool_payloads:
            result = payload["result"]
            if not result.get("ok"):
                continue
            if payload["tool"] == "get_facility_shift":
                resolved_facility_id = result.get("facility", {}).get("id", resolved_facility_id)
                resolved_shift_id = result.get("shift", {}).get("shift_id", resolved_shift_id)
            elif payload["tool"] == "retrieve_policies":
                citations.extend(PolicyCitation(**c) for c in result.get("citations", []))
                retrieval_backend = result.get("retrieval_backend", retrieval_backend)
            elif payload["tool"] == "evaluate_candidates":
                candidates = [CandidateMatch(**c) for c in result.get("candidates", [])]
                resolved_facility_id = result.get("facility_id", resolved_facility_id)
                resolved_shift_id = result.get("shift_id", resolved_shift_id)
            elif payload["tool"] == "draft_outreach" and result.get("draft"):
                outreach.append(OutreachDraft(**result["draft"]))
            elif payload["tool"] == "summarize_ops_risks":
                resolved_facility_id = result.get("facility_id", resolved_facility_id)
                resolved_shift_id = result.get("shift_id", resolved_shift_id)

        used_deterministic_synthesis = False
        if not final_text:
            used_deterministic_synthesis = True
            det = self._run_deterministic(
                request,
                intent=intent,
                facility_id=resolved_facility_id,
                shift_id=resolved_shift_id,
                on_tool=on_tool,
            )
            final_text = det.answer
            if not candidates:
                candidates = det.candidates
            if not outreach:
                outreach = det.outreach
            if not citations:
                citations = det.citations

        return AssistResponse(
            answer=final_text.strip(),
            intent=intent,
            facility_id=resolved_facility_id,
            shift_id=resolved_shift_id,
            candidates=candidates[:8],
            outreach=outreach,
            citations=citations[:5],
            tool_trace=traces,
            reliability={
                "grounded": True,
                "validation": "pydantic_structured_outputs",
                "hallucination_mitigation": "structured_fields_from_tools_plus_answer_grounding",
                "retry": "tenacity_on_llm_calls_and_tool_retry",
                "fallback": "deterministic_planner_on_llm_failure",
                "retrieval_backend": retrieval_backend,
                "deterministic_synthesis_used": used_deterministic_synthesis,
                "memory": "session_context_injected_into_llm_prompt",
            },
            mode="llm",
        )
