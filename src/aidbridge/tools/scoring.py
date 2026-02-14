from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from aidbridge.models import ApplicantForm, NeedScoreResult


def _clamp_int(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def _category_for(score: int) -> str:
    if score >= 75:
        return "high"
    if score >= 40:
        return "medium"
    return "low"


def _compute_income_per_person(form: ApplicantForm) -> float:
    household_size = form.household_size or form.family_members_count or (form.dependents_count + 1)
    household_size = max(1, household_size)
    return form.monthly_income_claimed / household_size


def _compute_request_to_income_ratio(form: ApplicantForm) -> float:
    income = form.monthly_income_claimed
    if income <= 0:
        return 0.0
    return form.requested_amount / income


def compute_need_score(form: ApplicantForm) -> tuple[int, list[str]]:
    """Deterministic, explainable need scoring rubric (0-100)."""
    score = 0
    reasons: list[str] = []

    income_per_person = _compute_income_per_person(form)

    if income_per_person <= 10_000:
        score += 40
        reasons.append("Low income per person")
    elif income_per_person <= 20_000:
        score += 28
        reasons.append("Moderate income per person")
    elif income_per_person <= 30_000:
        score += 15
        reasons.append("Constrained income per person")

    dependents = form.dependents_count
    if dependents >= 6:
        score += 20
        reasons.append("High dependents")
    elif dependents >= 4:
        score += 14
        reasons.append("Multiple dependents")
    elif dependents >= 2:
        score += 8
        reasons.append("Dependents in household")

    if form.housing_status == "rent":
        score += 10
        reasons.append("Rented housing")

    if form.medical_flag:
        score += 20
        reasons.append("Medical urgency")

    ratio = _compute_request_to_income_ratio(form)
    if form.monthly_income_claimed == 0 and form.requested_amount > 0:
        score += 10
        reasons.append("No income but aid requested")
    elif ratio >= 10:
        score += 12
        reasons.append("Requested amount very high vs income")
    elif ratio >= 5:
        score += 8
        reasons.append("Requested amount high vs income")
    elif ratio >= 2:
        score += 4
        reasons.append("Requested amount above monthly income")

    return _clamp_int(score, 0, 100), reasons


def compute_need_score_result(applicant: dict[str, Any]) -> NeedScoreResult:
    """Compatibility wrapper for legacy pipeline dict input."""
    form = ApplicantForm.model_construct(
        applicant_id=str(applicant.get("applicant_id") or applicant.get("id") or "unknown"),
        name=str(applicant.get("name") or applicant.get("full_name") or "unknown"),
        cnic=str(applicant.get("cnic") or applicant.get("national_id") or "00000-0000000-0"),
        phone=str(applicant.get("phone") or ""),
        address=str(applicant.get("address") or ""),
        city=str(applicant.get("city") or ""),
        household_size=int(
            applicant.get(
                "household_size",
                applicant.get("family_members_count", max(1, int(applicant.get("dependents", 0) or 0) + 1)),
            )
            or 1
        ),
        family_members_count=int(
            applicant.get(
                "family_members_count",
                applicant.get("household_size", max(1, int(applicant.get("dependents", 0) or 0) + 1)),
            )
            or 1
        ),
        dependents_count=max(0, int(applicant.get("dependents_count", applicant.get("dependents", 0)) or 0)),
        dependents=max(0, int(applicant.get("dependents", applicant.get("dependents_count", 0)) or 0)),
        monthly_income_claimed=float(
            applicant.get("monthly_income_claimed", applicant.get("monthly_income", 0)) or 0
        ),
        income_source=str(applicant.get("income_source", "other")).strip().lower(),
        housing_status=(
            str(applicant.get("housing_status", "rent")).strip().lower()
            if str(applicant.get("housing_status", "rent")).strip().lower() in {"rent", "own", "temporary"}
            else "rent"
        ),
        monthly_rent_amount=float(applicant.get("monthly_rent_amount", 0) or 0),
        aid_category=str(applicant.get("aid_category", "other")).strip().lower(),
        medical_flag=bool(applicant.get("medical_flag", applicant.get("urgent_medical", False))),
        requested_amount=float(applicant.get("requested_amount", 0) or 0),
        reason_text=str(applicant.get("reason_text", "")),
        data_processing_consent=bool(applicant.get("data_processing_consent", False)),
        verification_consent=bool(applicant.get("verification_consent", False)),
        submitted_at=datetime.now(timezone.utc),
    )

    score, reasons = compute_need_score(form)

    return NeedScoreResult(
        score=float(score),
        category=_category_for(score),
        factors={
            "income_per_person": round(_compute_income_per_person(form), 2),
            "dependents": float(form.dependents_count),
            "rent_flag": 1.0 if form.housing_status == "rent" else 0.0,
            "medical_flag": 1.0 if form.medical_flag else 0.0,
            "request_to_income_ratio": round(_compute_request_to_income_ratio(form), 3),
            "reasons_count": float(len(reasons)),
        },
    )
