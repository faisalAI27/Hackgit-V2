from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from aidbridge.models import (
    AidCategory,
    ApplicantForm,
    ApplicationCase,
    CNIC_PATTERN,
    Document,
    DocumentType,
    IncomeSource,
)


REQUIRED_DOCS_BY_AID_CATEGORY: dict[AidCategory, set[DocumentType]] = {
    AidCategory.FOOD: {DocumentType.CNIC_FRONT, DocumentType.UTILITY_BILL},
    AidCategory.MEDICAL: {
        DocumentType.CNIC_FRONT,
        DocumentType.UTILITY_BILL,
        DocumentType.MEDICAL_DOC,
    },
    AidCategory.EDUCATION: {
        DocumentType.CNIC_FRONT,
        DocumentType.UTILITY_BILL,
        DocumentType.SCHOOL_FEE_SLIP,
    },
    AidCategory.RENT: {
        DocumentType.CNIC_FRONT,
        DocumentType.UTILITY_BILL,
        DocumentType.RENT_AGREEMENT,
    },
    AidCategory.EMERGENCY: {DocumentType.CNIC_FRONT, DocumentType.UTILITY_BILL},
    AidCategory.OTHER: {DocumentType.CNIC_FRONT, DocumentType.UTILITY_BILL},
}

_ALLOWED_DOC_TYPES = {doc_type for doc_type in DocumentType}
_ALLOWED_INCOME_SOURCES = {source.value for source in IncomeSource}
_ALLOWED_AID_CATEGORIES = {category.value for category in AidCategory}


@dataclass
class IntakeValidationError(ValueError):
    errors: list[str]
    warnings: list[str]

    def __str__(self) -> str:
        return "; ".join(self.errors)


def _is_blank(value: object) -> bool:
    return not str(value or "").strip()


def _to_positive_int(value: object) -> int:
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0
    return parsed


def _to_non_negative_float(value: object) -> float:
    try:
        parsed = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return -1.0
    return parsed


def _normalize_aid_category(raw: AidCategory | str) -> AidCategory | None:
    text = raw.value if isinstance(raw, AidCategory) else str(raw or "").strip().lower()
    try:
        return AidCategory(text)
    except ValueError:
        return None


def _normalize_income_source(raw: IncomeSource | str) -> str:
    if isinstance(raw, IncomeSource):
        return raw.value
    return str(raw or "").strip().lower()


def _normalize_doc_type(raw: DocumentType | str | object) -> DocumentType | None:
    if isinstance(raw, DocumentType):
        return raw
    text = str(raw or "").strip().upper()
    try:
        return DocumentType(text)
    except ValueError:
        return None


def _missing_required_fields(form: ApplicantForm) -> list[str]:
    errors: list[str] = []

    required_text_fields = {
        "name": form.name,
        "cnic": form.cnic,
        "phone": form.phone,
        "address": form.address,
        "city": form.city,
        "reason_text": form.reason_text,
    }
    for field_name, value in required_text_fields.items():
        if _is_blank(value):
            errors.append(f"Missing required field: {field_name}")

    return errors


def validate_applicant_form(form: ApplicantForm) -> list[str]:
    errors = _missing_required_fields(form)

    if not _is_blank(form.cnic) and CNIC_PATTERN.match(str(form.cnic).strip()) is None:
        errors.append("cnic must be 13 digits or in 12345-1234567-1 format")

    household_size = form.household_size or form.family_members_count
    if _to_positive_int(household_size) <= 0:
        errors.append("household_size or family_members_count must be provided and > 0")

    dependents = form.dependents_count if form.dependents_count is not None else form.dependents
    if _to_positive_int(dependents) < 0:
        errors.append("dependents_count must be >= 0")

    if _to_non_negative_float(form.monthly_income_claimed) < 0:
        errors.append("monthly_income_claimed must be >= 0")

    if _to_non_negative_float(form.requested_amount) <= 0:
        errors.append("requested_amount must be > 0")

    if form.housing_status == "rent" and _to_non_negative_float(form.monthly_rent_amount) <= 0:
        errors.append("monthly_rent_amount is required and must be > 0 when housing_status is rent")

    income_source = _normalize_income_source(form.income_source)
    if income_source not in _ALLOWED_INCOME_SOURCES:
        allowed = ", ".join(sorted(_ALLOWED_INCOME_SOURCES))
        errors.append(f"income_source must be one of: {allowed}")

    aid_category = _normalize_aid_category(form.aid_category)
    if aid_category is None:
        allowed = ", ".join(sorted(_ALLOWED_AID_CATEGORIES))
        errors.append(f"aid_category must be one of: {allowed}")

    if form.data_processing_consent is not True:
        errors.append("data_processing_consent must be true")

    if form.verification_consent is not True:
        errors.append("verification_consent must be true")

    return errors


def validate_documents(form: ApplicantForm, documents: Iterable[Document]) -> list[str]:
    errors: list[str] = []

    aid_category = _normalize_aid_category(form.aid_category)
    if aid_category is None:
        # aid category errors are surfaced by form validation; avoid duplicate noise.
        return errors

    parsed_doc_types: list[DocumentType] = []
    for document in documents:
        normalized_type = _normalize_doc_type(document.doc_type)
        if normalized_type is None or normalized_type not in _ALLOWED_DOC_TYPES:
            errors.append(f"Unknown document doc_type for {document.doc_id}: {document.doc_type}")
            continue
        parsed_doc_types.append(normalized_type)

    required_docs = REQUIRED_DOCS_BY_AID_CATEGORY[aid_category]
    uploaded_docs = set(parsed_doc_types)

    missing_docs = sorted(required_docs - uploaded_docs, key=lambda item: item.value)
    if missing_docs:
        errors.append(
            "Missing required documents for "
            f"{aid_category.value}: {', '.join(doc.value for doc in missing_docs)}"
        )

    return errors


def validate_intake(case: ApplicationCase) -> tuple[ApplicationCase, list[str]]:
    errors = validate_applicant_form(case.form)
    errors.extend(validate_documents(case.form, case.documents))

    warnings: list[str] = []
    if not any(doc.doc_type == DocumentType.CNIC_BACK for doc in case.documents):
        warnings.append("CNIC_BACK not provided (optional)")

    if errors:
        raise IntakeValidationError(errors=errors, warnings=warnings)

    return case, warnings
