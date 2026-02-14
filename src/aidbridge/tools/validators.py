from __future__ import annotations

from typing import Any

from aidbridge.models import ApplicationCase, DocumentData, DocumentType, ValidationFinding
from aidbridge.storage import Storage, compute_file_hash


SIGNAL_WEIGHTS: dict[str, int] = {
    "DUPLICATE_CNIC": 30,
    "DUPLICATE_PHONE": 20,
    "DOC_HASH_REUSED": 35,
    "NAME_MISMATCH_FORM_CNIC": 15,
    "NAME_MISMATCH_FORM_UTILITY": 15,
    "NAME_MISMATCH_CNIC_UTILITY": 10,
    "ADDRESS_MISMATCH_FORM_UTILITY": 15,
    "ADDRESS_MISMATCH_CNIC_UTILITY": 10,
    "CLAIMED_INCOME_ZERO_BUT_PROOF_POSITIVE": 20,
    "REQUESTED_AMOUNT_DISPROPORTIONATE_TO_INCOME": 20,
}


def _norm(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _append_unique(signals: list[str], signal: str) -> None:
    if signal and signal not in signals:
        signals.append(signal)


def _extract_field(doc_fields: dict[str, Any], *candidates: str) -> str:
    for key in candidates:
        value = doc_fields.get(key)
        normalized = _norm(value)
        if normalized:
            return normalized
    return ""


def _has_mismatch(reference: str, values: list[str]) -> bool:
    if not reference:
        return False
    valid_values = [v for v in values if v]
    if not valid_values:
        return False
    return any(v != reference for v in valid_values)


def _groups_disagree(group_a: list[str], group_b: list[str]) -> bool:
    values_a = {v for v in group_a if v}
    values_b = {v for v in group_b if v}
    if not values_a or not values_b:
        return False
    return values_a.isdisjoint(values_b)


def compute_risk_signals(case: ApplicationCase, storage: Storage) -> list[str]:
    signals: list[str] = []

    if storage.is_duplicate_cnic(case.form.cnic):
        _append_unique(signals, "DUPLICATE_CNIC")

    is_duplicate_phone = getattr(storage, "is_duplicate_phone", None)
    if callable(is_duplicate_phone) and is_duplicate_phone(case.form.phone):
        _append_unique(signals, "DUPLICATE_PHONE")

    cnic_names: list[str] = []
    cnic_addresses: list[str] = []
    utility_names: list[str] = []
    utility_addresses: list[str] = []
    salary_proof_values: list[float] = []

    for doc in case.documents:
        doc_type = doc.doc_type
        fields = doc.extracted_fields or {}

        # Document hash reuse check; once computed, store hash for later cases.
        digest = (doc.hash or "").strip()
        if not digest:
            computed = compute_file_hash(doc.file_path)
            if computed:
                digest = computed
                doc.hash = computed

        if digest:
            if storage.is_doc_hash_seen(digest):
                _append_unique(signals, "DOC_HASH_REUSED")
            storage.store_doc_hash(digest, doc.doc_id, case.form.applicant_id)

        if doc_type in {DocumentType.CNIC_FRONT, DocumentType.CNIC_BACK}:
            cnic_names.append(_extract_field(fields, "name", "full_name", "bill_name"))
            cnic_addresses.append(_extract_field(fields, "address", "bill_address"))

        if doc_type == DocumentType.UTILITY_BILL:
            utility_names.append(_extract_field(fields, "bill_name", "name", "full_name"))
            utility_addresses.append(_extract_field(fields, "bill_address", "address"))

        if doc_type == DocumentType.INCOME_PROOF:
            salary = _to_float(fields.get("salary_amount", fields.get("monthly_income")), 0.0)
            if salary > 0:
                salary_proof_values.append(salary)

    form_name = _norm(case.form.name)
    form_address = _norm(case.form.address)

    if _has_mismatch(form_name, cnic_names):
        _append_unique(signals, "NAME_MISMATCH_FORM_CNIC")
    if _has_mismatch(form_name, utility_names):
        _append_unique(signals, "NAME_MISMATCH_FORM_UTILITY")
    if _groups_disagree(cnic_names, utility_names):
        _append_unique(signals, "NAME_MISMATCH_CNIC_UTILITY")

    if _has_mismatch(form_address, utility_addresses):
        _append_unique(signals, "ADDRESS_MISMATCH_FORM_UTILITY")
    if _groups_disagree(cnic_addresses, utility_addresses):
        _append_unique(signals, "ADDRESS_MISMATCH_CNIC_UTILITY")

    claimed_income = case.form.monthly_income_claimed
    if claimed_income == 0 and any(value > 0 for value in salary_proof_values):
        _append_unique(signals, "CLAIMED_INCOME_ZERO_BUT_PROOF_POSITIVE")

    requested_amount = case.form.requested_amount
    if claimed_income > 0 and requested_amount > claimed_income * 8:
        _append_unique(signals, "REQUESTED_AMOUNT_DISPROPORTIONATE_TO_INCOME")
    elif claimed_income == 0 and requested_amount >= 1000:
        _append_unique(signals, "REQUESTED_AMOUNT_DISPROPORTIONATE_TO_INCOME")

    return signals


def compute_fraud_score(signals: list[str]) -> int:
    total = 0
    for signal in dict.fromkeys(signals):
        total += SIGNAL_WEIGHTS.get(signal, 0)
    return min(100, max(0, total))


# Backward-compatible validation helper used by legacy pipeline pieces.
def run_checks(
    applicant: dict[str, Any], documents: list[DocumentData]
) -> tuple[list[ValidationFinding], float]:
    findings: list[ValidationFinding] = []

    required = ["id", "full_name", "national_id", "monthly_income", "household_size"]
    for field in required:
        if field not in applicant:
            findings.append(
                ValidationFinding(
                    code="MISSING_FIELD",
                    severity="high",
                    message=f"Application is missing required field: {field}",
                )
            )

    app_name = _norm(applicant.get("full_name"))
    app_nid = _norm(applicant.get("national_id"))
    app_income = _to_float(applicant.get("monthly_income"), 0.0)

    seen_doc_types: set[str] = set()
    doc_incomes: list[float] = []

    for doc in documents:
        if doc.doc_type in seen_doc_types:
            findings.append(
                ValidationFinding(
                    code="DUPLICATE_DOC_TYPE",
                    severity="low",
                    message=f"Duplicate document type detected: {doc.doc_type}",
                )
            )
        seen_doc_types.add(doc.doc_type)

        doc_name = _norm(doc.fields.get("full_name"))
        if doc_name and app_name and doc_name != app_name:
            findings.append(
                ValidationFinding(
                    code="NAME_MISMATCH",
                    severity="high",
                    message=(
                        f"Name mismatch between application and {doc.doc_type} "
                        f"({doc.fields.get('full_name')!r})."
                    ),
                )
            )

        doc_nid = _norm(doc.fields.get("national_id"))
        if doc_nid and app_nid and doc_nid != app_nid:
            findings.append(
                ValidationFinding(
                    code="ID_MISMATCH",
                    severity="high",
                    message=f"National ID mismatch in {doc.doc_type}.",
                )
            )

        if "monthly_income" in doc.fields:
            doc_incomes.append(_to_float(doc.fields.get("monthly_income"), app_income))

    for doc_income in doc_incomes:
        if app_income <= 0:
            continue
        diff_ratio = abs(doc_income - app_income) / app_income
        if diff_ratio > 0.25:
            findings.append(
                ValidationFinding(
                    code="INCOME_INCONSISTENCY",
                    severity="medium",
                    message=(
                        "Income differs by more than 25% between application "
                        "and supporting documents."
                    ),
                )
            )
            break

    severity_points = {"high": 40, "medium": 20, "low": 10}
    fraud_score = min(100.0, sum(severity_points.get(f.severity, 0) for f in findings))
    return findings, fraud_score
