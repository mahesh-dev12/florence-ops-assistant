from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from app.models.schemas import OutreachDraft, OutreachRecord


class OutreachStore:
    """In-memory human-in-the-loop queue for outreach drafts."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: dict[str, OutreachRecord] = {}

    def register_drafts(
        self,
        drafts: list[OutreachDraft],
        *,
        session_id: str | None,
        facility_id: str | None,
        shift_id: str | None,
        query: str | None = None,
    ) -> list[OutreachDraft]:
        registered: list[OutreachDraft] = []
        with self._lock:
            for draft in drafts:
                draft_id = draft.draft_id or f"OUT-{uuid.uuid4().hex[:8].upper()}"
                record = OutreachRecord(
                    draft_id=draft_id,
                    clinician_id=draft.clinician_id,
                    clinician_name=draft.clinician_name,
                    channel=draft.channel,
                    subject=draft.subject,
                    body=draft.body,
                    grounded_facts=list(draft.grounded_facts),
                    approval_status="pending",
                    session_id=session_id,
                    facility_id=facility_id,
                    shift_id=shift_id,
                    source_query=query,
                    created_at=datetime.now(timezone.utc).isoformat(),
                    updated_at=datetime.now(timezone.utc).isoformat(),
                )
                self._items[draft_id] = record
                registered.append(
                    draft.model_copy(
                        update={"draft_id": draft_id, "approval_status": "pending"}
                    )
                )
        return registered

    def list_pending(self) -> list[OutreachRecord]:
        with self._lock:
            return [item for item in self._items.values() if item.approval_status == "pending"]

    def list_all(self) -> list[OutreachRecord]:
        with self._lock:
            return list(self._items.values())

    def get(self, draft_id: str) -> OutreachRecord | None:
        with self._lock:
            return self._items.get(draft_id)

    def decide(
        self,
        draft_id: str,
        *,
        action: Literal["approve", "reject", "edit"],
        body: str | None = None,
        reviewer: str = "ops_coordinator",
    ) -> OutreachRecord:
        with self._lock:
            record = self._items.get(draft_id)
            if not record:
                raise KeyError(f"Unknown draft_id: {draft_id}")
            now = datetime.now(timezone.utc).isoformat()
            if action == "edit":
                if not body or not body.strip():
                    raise ValueError("Edited outreach body is required")
                updated = record.model_copy(
                    update={
                        "body": body.strip(),
                        "approval_status": "edited",
                        "reviewed_by": reviewer,
                        "updated_at": now,
                        "audit_note": "Body edited; awaiting re-approval",
                    }
                )
            elif action == "approve":
                updated = record.model_copy(
                    update={
                        "approval_status": "approved",
                        "reviewed_by": reviewer,
                        "updated_at": now,
                        "audit_note": "Approved for send queue (simulated)",
                    }
                )
            else:
                updated = record.model_copy(
                    update={
                        "approval_status": "rejected",
                        "reviewed_by": reviewer,
                        "updated_at": now,
                        "audit_note": "Rejected by coordinator",
                    }
                )
            self._items[draft_id] = updated
            return updated

    def summary(self) -> dict[str, Any]:
        with self._lock:
            counts = {"pending": 0, "approved": 0, "rejected": 0, "edited": 0}
            for item in self._items.values():
                counts[item.approval_status] = counts.get(item.approval_status, 0) + 1
            return {"total": len(self._items), "counts": counts}


OUTREACH_STORE = OutreachStore()
