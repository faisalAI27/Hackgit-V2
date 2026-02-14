from __future__ import annotations

from aidbridge.intake_validation import REQUIRED_DOCS_BY_AID_CATEGORY
from aidbridge.models import (
    AidCategory,
    AllocationResult,
    ApplicationCase,
    DecisionReport,
    DecisionStatus,
    DocumentType,
    NeedScoreResult,
    ValidationFinding,
)
from aidbridge.tools.allocation import recommend_amount

def _required_doc_types(case: ApplicationCase) -> set[DocumentType]:
    if isinstance(case.form.aid_category, AidCategory):
        category_raw = case.form.aid_category.value
    else:
        category_raw = str(case.form.aid_category).strip().lower()
    try:
        aid_category = AidCategory(category_raw)
    except ValueError:
        aid_category = AidCategory.OTHER
    return set(REQUIRED_DOCS_BY_AID_CATEGORY[aid_category])


def _missing_doc_types(case: ApplicationCase) -> list[DocumentType]:
    required = _required_doc_types(case)
    present = {doc.doc_type for doc in case.documents}
    return sorted(required - present, key=lambda item: item.value)


def _friendly_signal(signal: str) -> str:
    text = signal.replace("_", " ").strip().lower()
    return text.capitalize() if text else signal


def _need_reasons_from_case(case: ApplicationCase) -> list[str]:
    raw = case.derived_profile.get("need_reasons", [])
    if isinstance(raw, list):
        cleaned = [str(item).strip() for item in raw if str(item).strip()]
        if cleaned:
            return cleaned

    if case.need_score >= 80:
        return ["Severe need profile"]
    if case.need_score >= 60:
        return ["Elevated need profile"]
    if case.need_score >= 40:
        return ["Moderate need profile"]
    return ["Low need profile"]


def _steps_for_missing_docs(missing_docs: list[DocumentType]) -> list[str]:
    steps: list[str] = []
    for doc_type in missing_docs:
        if doc_type == DocumentType.UTILITY_BILL:
            steps.append("Submit latest utility bill")
        elif doc_type in {DocumentType.CNIC_FRONT, DocumentType.CNIC_BACK}:
            steps.append("Submit clear CNIC front/back images")
        elif doc_type == DocumentType.INCOME_PROOF:
            steps.append("Submit salary slip or income proof")
        elif doc_type == DocumentType.MEDICAL_DOC:
            steps.append("Submit recent medical documentation")
        elif doc_type == DocumentType.RENT_AGREEMENT:
            steps.append("Submit active rent agreement")
    # Keep unique order.
    return list(dict.fromkeys(steps))


def _decide_status(case: ApplicationCase, docs_complete: bool) -> DecisionStatus:
    fraud = case.fraud_score
    need = case.need_score

    if fraud >= 85:
        return DecisionStatus.REJECT
    if not docs_complete:
        return DecisionStatus.REQUEST_MORE_INFO
    if fraud >= 70:
        return DecisionStatus.NEEDS_REVIEW
    if fraud >= 40:
        return DecisionStatus.NEEDS_REVIEW
    if need >= 60:
        return DecisionStatus.AUTO_APPROVE
    return DecisionStatus.NEEDS_REVIEW


def build_decision_report(case: ApplicationCase, available_funds: int) -> DecisionReport:
    missing_docs = _missing_doc_types(case)
    docs_complete = len(missing_docs) == 0

    recommended_amount, allocation_reasons = recommend_amount(
        need_score=int(round(case.need_score)),
        fraud_score=int(round(case.fraud_score)),
        requested_amount=int(round(case.form.requested_amount)),
        available_funds=int(round(available_funds)),
    )

    status = _decide_status(case, docs_complete)

    fraud_reasons = [_friendly_signal(signal) for signal in case.risk_signals]
    need_reasons = _need_reasons_from_case(case)

    reasons = fraud_reasons + need_reasons + allocation_reasons
    if not docs_complete:
        reasons.append("Missing required documents")
    reasons = list(dict.fromkeys(reasons))

    if status == DecisionStatus.AUTO_APPROVE:
        next_steps = [
            "Proceed with disbursement",
            "Run post-disbursement audit sample",
        ]
    elif status == DecisionStatus.REQUEST_MORE_INFO:
        next_steps = _steps_for_missing_docs(missing_docs) or [
            "Submit additional supporting documents"
        ]
    elif status == DecisionStatus.NEEDS_REVIEW:
        next_steps = [
            "Schedule field verification",
            "Escalate case to manual reviewer",
        ]
    else:
        next_steps = [
            "Schedule field verification",
            "Escalate to fraud investigation",
        ]

    return DecisionReport(
        status=status,
        fraud_score=round(float(case.fraud_score), 2),
        need_score=round(float(case.need_score), 2),
        recommended_amount=float(recommended_amount),
        reasons=reasons,
        next_steps=next_steps,
        applicant_id=case.form.applicant_id,
    )


def build_explanation(
    applicant_id: str,
    findings: list[ValidationFinding],
    fraud_score: float,
    need_score: NeedScoreResult,
    allocation: AllocationResult,
) -> str:
    issues = "none" if not findings else ", ".join(f.code for f in findings)
    reasons = "none" if not allocation.reason_codes else ", ".join(allocation.reason_codes)

    return (
        f"Applicant {applicant_id}: need score {need_score.score} ({need_score.category}), "
        f"fraud score {fraud_score}. Findings: {issues}. "
        f"Recommended allocation ${allocation.amount} with {allocation.priority} priority. "
        f"Decision modifiers: {reasons}."
    )
