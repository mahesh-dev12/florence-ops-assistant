from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from app.config import get_settings
from app.models.schemas import CandidateMatch, RiskLevel


CREDENTIAL_ALIASES = {
    "bls": "BLS",
    "acls": "ACLS",
    "pals": "PALS",
    "nihss": "NIHSS",
    "tb": "TB_TEST",
    "tb test": "TB_TEST",
    "covid": "COVID_VACCINE",
    "covid vaccination": "COVID_VACCINE",
    "covid vaccine": "COVID_VACCINE",
    "rn license": "RN_LICENSE",
    "california rn license": "RN_LICENSE",
    "active california rn license": "RN_LICENSE",
}


def reference_date() -> date:
    return datetime.strptime(get_settings().reference_date, "%Y-%m-%d").date()


def days_until(expires_on: str, as_of: date | None = None) -> int:
    as_of = as_of or reference_date()
    expires = datetime.strptime(expires_on, "%Y-%m-%d").date()
    return (expires - as_of).days


def credential_status(credential: dict[str, Any], as_of: date | None = None) -> dict[str, Any]:
    as_of = as_of or reference_date()
    remaining = days_until(credential["expires_on"], as_of)
    status = credential.get("status", "active")
    if remaining < 0 or status == "expired":
        risk = "expired"
    elif remaining <= 7:
        risk = "high"
    elif remaining <= 14:
        risk = "medium"
    else:
        risk = "ok"
    return {
        "type": credential.get("type"),
        "state": credential.get("state"),
        "expires_on": credential.get("expires_on"),
        "days_remaining": remaining,
        "risk": risk,
    }


def required_credentials_for_unit(unit: str) -> set[str]:
    unit = unit.upper()
    base = {"BLS", "COVID_VACCINE"}
    if unit == "ICU":
        return base | {"ACLS", "RN_LICENSE"}
    if unit == "ED":
        return base | {"ACLS", "PALS", "RN_LICENSE"}
    if unit == "MED-SURG":
        return base | {"RN_LICENSE"}
    return base | {"RN_LICENSE"}


@dataclass
class PolicyRules:
    """Structured rules extracted from retrieved policy text (RAG → decisions)."""

    required_credentials: set[str] = field(default_factory=set)
    preferred_credentials: set[str] = field(default_factory=set)
    block_expired: set[str] = field(default_factory=set)
    license_min_days: int | None = None
    high_risk_days: int = 7
    medium_risk_days: int = 14
    incident_block_threshold: int = 2
    reject_lpn_for_rn: bool = False
    require_tb_valid_days: int | None = None
    applied_from: list[str] = field(default_factory=list)


def extract_policy_rules(policy_hints: list[str] | None, unit: str) -> PolicyRules:
    rules = PolicyRules(required_credentials=required_credentials_for_unit(unit))
    if not policy_hints:
        return rules

    joined = "\n".join(policy_hints)
    lowered = joined.lower()
    rules.applied_from.append(f"base_unit_requirements:{unit or 'GENERAL'}")

    # Required credentials mentioned as mandatory / requires / must
    for alias, cred in CREDENTIAL_ALIASES.items():
        pattern = rf"(mandatory|requires?|must have|must be|required)[^.\\n]{{0,40}}{re.escape(alias)}"
        if re.search(pattern, lowered):
            rules.required_credentials.add(cred)
            rules.applied_from.append(f"required:{cred}")

    # Preferred but not mandatory
    for alias, cred in CREDENTIAL_ALIASES.items():
        if re.search(rf"{re.escape(alias)}[^.\\n]{{0,30}}preferred", lowered) or re.search(
            rf"preferred[^.\\n]{{0,30}}{re.escape(alias)}", lowered
        ):
            if "not mandatory" in lowered or "not required" in lowered:
                rules.preferred_credentials.add(cred)
                rules.required_credentials.discard(cred)
                rules.applied_from.append(f"preferred_not_required:{cred}")

    # Explicit expired credential blocks
    for alias, cred in CREDENTIAL_ALIASES.items():
        if re.search(rf"expired {re.escape(alias)}", lowered) and (
            "not eligible" in lowered or "block" in lowered or "are not eligible" in lowered
        ):
            rules.block_expired.add(cred)
            rules.required_credentials.add(cred)
            rules.applied_from.append(f"block_expired:{cred}")

    if "lpns are not accepted" in lowered or "lpn are not accepted" in lowered:
        rules.reject_lpn_for_rn = True
        rules.applied_from.append("reject_lpn_for_rn")

    days_match = re.search(r"valid for at least (\d+) days", lowered)
    if days_match:
        rules.license_min_days = int(days_match.group(1))
        rules.applied_from.append(f"license_min_days:{rules.license_min_days}")

    if "within 14 days" in lowered:
        rules.medium_risk_days = 14
        rules.applied_from.append("medium_risk_days:14")
    if "within 7 days" in lowered:
        rules.high_risk_days = 7
        rules.require_tb_valid_days = 7
        rules.applied_from.append("high_risk_days:7")

    if ("2 or more documented incidents" in lowered) or ("2 or more" in lowered and "incident" in lowered):
        rules.incident_block_threshold = 2
        rules.applied_from.append("incident_block_threshold:2")

    if "tb test" in lowered:
        rules.require_tb_valid_days = rules.require_tb_valid_days or 7
        rules.applied_from.append("tb_validity_check")

    return rules


def evaluate_clinician_for_shift(
    clinician: dict[str, Any],
    facility: dict[str, Any],
    shift: dict[str, Any],
    policy_hints: list[str] | None = None,
) -> CandidateMatch:
    blockers: list[str] = []
    warnings: list[str] = []
    strengths: list[str] = []
    credential_risks: list[str] = []
    policy_applications: list[str] = []

    role_required = shift.get("role_required", "RN")
    specialty_preferred = shift.get("specialty_preferred")
    shift_date = shift.get("date")
    shift_name = shift.get("shift")
    state = facility.get("state")
    unit = facility.get("unit", "")
    rules = extract_policy_rules(policy_hints, unit)
    policy_applications.extend(rules.applied_from[:8])

    if clinician.get("role") != role_required:
        blockers.append(f"Role mismatch: needs {role_required}, candidate is {clinician.get('role')}")
    if rules.reject_lpn_for_rn and role_required == "RN" and clinician.get("role") == "LPN":
        blockers.append("Policy: LPNs are not accepted for RN-budgeted shifts")

    if state and state not in clinician.get("states_licensed", []):
        blockers.append(f"Missing {state} license / privilege")

    if shift_date and shift_date not in clinician.get("availability", []):
        blockers.append(f"Not available on {shift_date}")

    if specialty_preferred and clinician.get("specialty") == specialty_preferred:
        strengths.append(f"Exact specialty match: {specialty_preferred}")
    elif specialty_preferred:
        warnings.append(f"Specialty preferred is {specialty_preferred}; candidate is {clinician.get('specialty')}")

    if clinician.get("preferred_shift") == shift_name:
        strengths.append(f"Preferred shift aligns ({shift_name})")

    years = clinician.get("years_experience", 0)
    if years >= 5:
        strengths.append(f"{years} years experience")
    elif years < 2 and unit == "ICU":
        warnings.append("Under 2 years ICU experience")

    incidents = clinician.get("incidents_last_12mo", 0)
    if incidents >= rules.incident_block_threshold:
        blockers.append(
            f"{incidents} incidents in last 12 months — manager approval required "
            f"(policy threshold {rules.incident_block_threshold})"
        )
    elif incidents == 1:
        warnings.append("1 incident in last 12 months — disclose per policy")

    present = {c.get("type") for c in clinician.get("credentials", [])}
    for cred_type in sorted(rules.required_credentials):
        if cred_type.endswith("_LICENSE"):
            license_creds = [
                c
                for c in clinician.get("credentials", [])
                if str(c.get("type", "")).endswith("_LICENSE")
                and (c.get("state") == state or state is None)
            ]
            for license_cred in license_creds:
                status = credential_status(license_cred)
                remaining = status["days_remaining"]
                if status["risk"] == "expired":
                    blockers.append(f"{license_cred['type']} expired on {license_cred['expires_on']}")
                    credential_risks.append(f"{license_cred['type']}: expired")
                elif rules.license_min_days is not None and remaining < rules.license_min_days:
                    warnings.append(
                        f"{license_cred['type']} valid only {remaining} days "
                        f"(policy requires ≥{rules.license_min_days} unless renewal on file)"
                    )
                    credential_risks.append(f"{license_cred['type']}: medium")
                    policy_applications.append(f"license_min_days_applied:{license_cred['type']}")
                elif remaining <= rules.high_risk_days:
                    warnings.append(
                        f"{license_cred['type']} expires in {remaining} days ({license_cred['expires_on']}) — high risk"
                    )
                    credential_risks.append(f"{license_cred['type']}: high")
                elif remaining <= rules.medium_risk_days:
                    warnings.append(
                        f"{license_cred['type']} expires in {remaining} days — renewal confirmation required"
                    )
                    credential_risks.append(f"{license_cred['type']}: medium")
            continue

        if cred_type not in present:
            blockers.append(f"Missing required credential: {cred_type}")
            continue

        cred = next(c for c in clinician["credentials"] if c["type"] == cred_type)
        status = credential_status(cred)
        if status["risk"] == "expired" or (
            cred_type in rules.block_expired and status["days_remaining"] < 0
        ):
            blockers.append(f"{cred_type} expired on {cred['expires_on']}")
            credential_risks.append(f"{cred_type}: expired")
            if cred_type in rules.block_expired:
                policy_applications.append(f"block_expired_applied:{cred_type}")
        elif status["days_remaining"] <= rules.high_risk_days:
            warnings.append(f"{cred_type} expires in {status['days_remaining']} days — high risk")
            credential_risks.append(f"{cred_type}: high")
        elif status["days_remaining"] <= rules.medium_risk_days:
            warnings.append(f"{cred_type} expires in {status['days_remaining']} days — medium risk")
            credential_risks.append(f"{cred_type}: medium")

    for cred_type in sorted(rules.preferred_credentials):
        if cred_type not in present:
            warnings.append(f"Preferred credential missing: {cred_type}")
        else:
            strengths.append(f"Has preferred credential: {cred_type}")

    if rules.require_tb_valid_days is not None:
        tb = next((c for c in clinician.get("credentials", []) if c.get("type") == "TB_TEST"), None)
        if tb:
            status = credential_status(tb)
            if status["days_remaining"] < rules.require_tb_valid_days:
                warnings.append(
                    f"TB test expires in {status['days_remaining']} days — policy requires validity "
                    f"through assignment / ≥{rules.require_tb_valid_days}d"
                )
                credential_risks.append("TB_TEST: high")
                policy_applications.append("tb_validity_applied")

    score = 100.0
    score -= 35 * len(blockers)
    score -= 8 * len(warnings)
    score += 6 * len(strengths)
    score += max(0, clinician.get("rating", 0) - 4.0) * 8
    score = max(0.0, min(100.0, round(score, 1)))

    if blockers:
        risk = RiskLevel.blocked
        eligible = False
    elif any(r.endswith(": high") or r.endswith(": expired") for r in credential_risks):
        risk = RiskLevel.high
        eligible = True
    elif warnings or any(r.endswith(": medium") for r in credential_risks):
        risk = RiskLevel.medium
        eligible = True
    else:
        risk = RiskLevel.low if strengths else RiskLevel.none
        eligible = True

    # Attach policy application breadcrumbs into strengths for explainability when eligible.
    if policy_applications and eligible:
        strengths.append("Policy rules applied: " + ", ".join(dict.fromkeys(policy_applications)))

    return CandidateMatch(
        clinician_id=clinician["id"],
        name=clinician["name"],
        role=clinician["role"],
        specialty=clinician["specialty"],
        score=score,
        risk=risk,
        blockers=blockers,
        warnings=warnings,
        strengths=strengths,
        eligible=eligible,
        credential_risks=credential_risks,
    )
