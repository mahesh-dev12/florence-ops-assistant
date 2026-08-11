from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import get_settings


def _load_json(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


@lru_cache
def load_clinicians() -> list[dict[str, Any]]:
    return _load_json(get_settings().data_dir / "clinicians.json")


@lru_cache
def load_facilities() -> list[dict[str, Any]]:
    return _load_json(get_settings().data_dir / "facilities.json")


@lru_cache
def load_policy_docs() -> list[dict[str, Any]]:
    return _load_json(get_settings().data_dir / "policy_docs.json")


def get_clinician(clinician_id: str) -> dict[str, Any] | None:
    return next((c for c in load_clinicians() if c["id"] == clinician_id), None)


def get_facility(facility_id: str) -> dict[str, Any] | None:
    return next((f for f in load_facilities() if f["id"] == facility_id), None)


def find_shift(facility_id: str | None = None, shift_id: str | None = None) -> dict[str, Any] | None:
    for facility in load_facilities():
        if facility_id and facility["id"] != facility_id:
            continue
        for shift in facility.get("shift_needs", []):
            if shift_id and shift["shift_id"] != shift_id:
                continue
            if shift_id or facility_id:
                return {"facility": facility, "shift": shift}
    return None


def resolve_facility_by_text(text: str) -> dict[str, Any] | None:
    import re

    lowered = text.lower()
    for facility in load_facilities():
        candidates = [
            facility["id"].lower(),
            facility["name"].lower(),
            facility["city"].lower(),
            facility["unit"].lower(),
        ]
        for token in candidates:
            if not token:
                continue
            # Require word-boundary matches so short tokens like "ed" don't
            # hit inside unrelated words (e.g. "schEDuling").
            if re.search(rf"\b{re.escape(token)}\b", lowered):
                return facility
    aliases = {
        "bayview": "FAC-2001",
        "harborview": "FAC-2002",
        "pacific": "FAC-2003",
        "pacific ed": "FAC-2003",
        "emergency center": "FAC-2003",
        "med-surg": "FAC-2002",
        "medsurg": "FAC-2002",
        "icu": "FAC-2001",
        "ed": "FAC-2003",
    }
    for alias, facility_id in aliases.items():
        if re.search(rf"\b{re.escape(alias)}\b", lowered):
            return get_facility(facility_id)
    return None
