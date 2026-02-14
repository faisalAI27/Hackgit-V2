from __future__ import annotations

from aidbridge.models import ApplicantForm, ApplicationCase, DecisionStatus, Document, DocumentType
from aidbridge.pipeline import run_case
from aidbridge.storage import Storage


def test_pipeline_smoke_stub_ocr_end_to_end(
    tmp_path,
    fixed_form_low_income_large_family: ApplicantForm,
    dummy_storage: Storage,
    available_funds: int,
) -> None:
    cnic_front = tmp_path / "cnic_front.txt"
    utility_bill = tmp_path / "utility_bill.txt"
    income_proof = tmp_path / "income_proof.txt"

    cnic_front.write_text(
        "Name: Sara Khan\nCNIC: 12345-1234567-1\nAddress: Street 1, Karachi\n",
        encoding="utf-8",
    )
    utility_bill.write_text(
        "Bill Name: Sara Khan\nBill Address: Street 1, Karachi\nDate: 2026-02-14\n",
        encoding="utf-8",
    )
    income_proof.write_text(
        "Employer: AidBridge Pvt Ltd\nSalary: 12000\n",
        encoding="utf-8",
    )

    case = ApplicationCase(
        form=fixed_form_low_income_large_family,
        documents=[
            Document(doc_id="DOC1", doc_type=DocumentType.CNIC_FRONT, file_path=str(cnic_front)),
            Document(doc_id="DOC2", doc_type=DocumentType.UTILITY_BILL, file_path=str(utility_bill)),
            Document(doc_id="DOC3", doc_type=DocumentType.INCOME_PROOF, file_path=str(income_proof)),
        ],
    )

    report, filled_case = run_case(
        case=case,
        storage=dummy_storage,
        available_funds=available_funds,
    )

    assert report.status in set(DecisionStatus), f"Unexpected decision status: {report.status}."
    assert report.fraud_score >= 0, f"Expected non-negative fraud score, got {report.fraud_score}."
    assert report.need_score >= 0, f"Expected non-negative need score, got {report.need_score}."
    assert (
        report.recommended_amount <= available_funds
    ), f"Recommendation should be <= available funds ({available_funds}), got {report.recommended_amount}."

    assert filled_case.risk_signals is not None, "Case risk_signals should be populated after run_case."
    assert "need_reasons" in filled_case.derived_profile, "Case derived_profile must include need_reasons."
    assert (
        filled_case.allocation is not None
    ), "Case allocation should be set by allocator agent in integration flow."


def test_pipeline_returns_request_more_info_when_required_docs_missing(
    tmp_path,
    fixed_form_low_income_large_family: ApplicantForm,
    dummy_storage: Storage,
    available_funds: int,
) -> None:
    cnic_front = tmp_path / "cnic_front.txt"
    utility_bill = tmp_path / "utility_bill.txt"

    cnic_front.write_text("Name: Sara Khan\nCNIC: 12345-1234567-1\n", encoding="utf-8")
    utility_bill.write_text("Bill Name: Sara Khan\nBill Address: Street 1, Karachi\n", encoding="utf-8")

    medical_form = fixed_form_low_income_large_family.model_copy(update={"aid_category": "medical"})
    case = ApplicationCase(
        form=medical_form,
        documents=[
            Document(doc_id="DOC1", doc_type=DocumentType.CNIC_FRONT, file_path=str(cnic_front)),
            Document(doc_id="DOC2", doc_type=DocumentType.UTILITY_BILL, file_path=str(utility_bill)),
        ],
    )

    report, _filled_case = run_case(
        case=case,
        storage=dummy_storage,
        available_funds=available_funds,
    )

    assert (
        report.status == DecisionStatus.REQUEST_MORE_INFO
    ), f"Expected REQUEST_MORE_INFO when required docs are missing, got {report.status}."
    assert report.reasons and report.reasons[0] == "Intake validation failed", (
        f"Expected explicit intake validation failure reason, got {report.reasons}"
    )
