from __future__ import annotations

from aidbridge.intake_validation import IntakeValidationError, validate_intake
from aidbridge.models import ApplicationCase, Document, DocumentType


def test_missing_consent_fails_validation(case_with_docs_prefilled_fields: ApplicationCase) -> None:
    case = case_with_docs_prefilled_fields.model_copy(
        deep=True,
        update={
            "form": case_with_docs_prefilled_fields.form.model_copy(
                update={"data_processing_consent": False}
            )
        },
    )

    try:
        validate_intake(case)
        assert False, "Expected validation failure when consent is missing."
    except IntakeValidationError as exc:
        assert any("data_processing_consent" in err for err in exc.errors), (
            f"Expected consent error, got {exc.errors}"
        )


def test_rent_without_monthly_rent_amount_fails(case_with_docs_prefilled_fields: ApplicationCase) -> None:
    case = case_with_docs_prefilled_fields.model_copy(
        deep=True,
        update={
            "form": case_with_docs_prefilled_fields.form.model_copy(
                update={"housing_status": "rent", "monthly_rent_amount": 0}
            )
        },
    )

    try:
        validate_intake(case)
        assert False, "Expected validation failure when rent amount is missing for rent housing."
    except IntakeValidationError as exc:
        assert any("monthly_rent_amount" in err for err in exc.errors), (
            f"Expected rent amount error, got {exc.errors}"
        )


def test_medical_category_without_medical_doc_fails(
    case_with_docs_prefilled_fields: ApplicationCase,
) -> None:
    case = case_with_docs_prefilled_fields.model_copy(
        deep=True,
        update={
            "form": case_with_docs_prefilled_fields.form.model_copy(update={"aid_category": "medical"})
        },
    )

    try:
        validate_intake(case)
        assert False, "Expected validation failure when MEDICAL_DOC is missing for medical aid."
    except IntakeValidationError as exc:
        assert any("MEDICAL_DOC" in err for err in exc.errors), (
            f"Expected MEDICAL_DOC error, got {exc.errors}"
        )


def test_unknown_aid_category_fails(case_with_docs_prefilled_fields: ApplicationCase) -> None:
    case = case_with_docs_prefilled_fields.model_copy(
        deep=True,
        update={
            "form": case_with_docs_prefilled_fields.form.model_copy(update={"aid_category": "invalid_aid"})
        },
    )

    try:
        validate_intake(case)
        assert False, "Expected validation failure for unknown aid_category."
    except IntakeValidationError as exc:
        assert any("aid_category" in err for err in exc.errors), (
            f"Expected aid_category error, got {exc.errors}"
        )


def test_good_case_passes_validation(case_with_docs_prefilled_fields: ApplicationCase) -> None:
    case = case_with_docs_prefilled_fields.model_copy(
        deep=True,
        update={
            "documents": [
                Document(
                    doc_id="DOC-CNIC-F",
                    doc_type=DocumentType.CNIC_FRONT,
                    file_path="/tmp/cnic-front.txt",
                    hash="hash-cnic-front",
                    extracted_fields={"name": "Sara Khan", "cnic": "12345-1234567-1"},
                ),
                Document(
                    doc_id="DOC-UTILITY",
                    doc_type=DocumentType.UTILITY_BILL,
                    file_path="/tmp/utility.txt",
                    hash="hash-utility",
                    extracted_fields={"bill_name": "Sara Khan", "bill_address": "Street 1, Karachi"},
                ),
            ]
        },
    )

    validated_case, warnings = validate_intake(case)

    assert validated_case.form.applicant_id == case.form.applicant_id
    assert isinstance(warnings, list)
