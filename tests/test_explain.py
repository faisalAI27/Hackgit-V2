from __future__ import annotations

from aidbridge.models import ApplicantForm, ApplicationCase, DecisionStatus, Document, DocumentType
from aidbridge.tools.explain import build_decision_report


def _complete_docs_for(form: ApplicantForm) -> list[Document]:
    docs = [
        Document(doc_id="CNIC-F", doc_type=DocumentType.CNIC_FRONT, file_path="cnic-front.txt"),
        Document(doc_id="CNIC-B", doc_type=DocumentType.CNIC_BACK, file_path="cnic-back.txt"),
        Document(doc_id="UTIL", doc_type=DocumentType.UTILITY_BILL, file_path="utility.txt"),
        Document(doc_id="INC", doc_type=DocumentType.INCOME_PROOF, file_path="income.txt"),
    ]
    if form.housing_status == "rent":
        docs.append(Document(doc_id="RENT", doc_type=DocumentType.RENT_AGREEMENT, file_path="rent.txt"))
    if form.medical_flag:
        docs.append(Document(doc_id="MED", doc_type=DocumentType.MEDICAL_DOC, file_path="medical.txt"))
    return docs


def test_decision_report_rejects_very_high_fraud(
    fixed_form_low_income_large_family: ApplicantForm,
    available_funds: int,
) -> None:
    case = ApplicationCase(
        form=fixed_form_low_income_large_family,
        documents=_complete_docs_for(fixed_form_low_income_large_family),
        risk_signals=["DOC_HASH_REUSED"],
        fraud_score=90,
        need_score=88,
        derived_profile={"need_reasons": ["Low income per person"]},
    )

    report = build_decision_report(case, available_funds=available_funds)

    assert report.status == DecisionStatus.REJECT, f"Expected REJECT, got {report.status}."
    assert report.recommended_amount == 0, "Expected zero recommendation for rejected case."


def test_decision_report_mid_fraud_requests_more_info_when_docs_missing(
    fixed_form_low_income_large_family: ApplicantForm,
    available_funds: int,
) -> None:
    case = ApplicationCase(
        form=fixed_form_low_income_large_family,
        documents=[
            Document(doc_id="CNIC-F", doc_type=DocumentType.CNIC_FRONT, file_path="cnic-front.txt")
        ],
        risk_signals=["ADDRESS_MISMATCH_FORM_UTILITY"],
        fraud_score=55,
        need_score=75,
        derived_profile={"need_reasons": ["High dependents"]},
    )

    report = build_decision_report(case, available_funds=available_funds)

    assert (
        report.status == DecisionStatus.REQUEST_MORE_INFO
    ), f"Expected REQUEST_MORE_INFO for mid fraud with missing docs, got {report.status}."


def test_decision_report_mid_fraud_needs_review_when_docs_complete(
    fixed_form_high_income_small_family: ApplicantForm,
    available_funds: int,
) -> None:
    case = ApplicationCase(
        form=fixed_form_high_income_small_family,
        documents=_complete_docs_for(fixed_form_high_income_small_family),
        risk_signals=["DUPLICATE_CNIC"],
        fraud_score=60,
        need_score=45,
        derived_profile={"need_reasons": ["Moderate need profile"]},
    )

    report = build_decision_report(case, available_funds=available_funds)

    assert (
        report.status == DecisionStatus.NEEDS_REVIEW
    ), f"Expected NEEDS_REVIEW for mid fraud with complete docs, got {report.status}."


def test_decision_report_auto_approves_low_fraud_high_need(
    fixed_form_low_income_large_family: ApplicantForm,
    available_funds: int,
) -> None:
    case = ApplicationCase(
        form=fixed_form_low_income_large_family,
        documents=_complete_docs_for(fixed_form_low_income_large_family),
        risk_signals=[],
        fraud_score=20,
        need_score=80,
        derived_profile={"need_reasons": ["Low income per person", "Medical urgency"]},
    )

    report = build_decision_report(case, available_funds=available_funds)

    assert (
        report.status == DecisionStatus.AUTO_APPROVE
    ), f"Expected AUTO_APPROVE for low-fraud high-need case, got {report.status}."
    assert report.reasons, "Decision report reasons should not be empty."
    assert report.next_steps, "Decision report next_steps should not be empty."
