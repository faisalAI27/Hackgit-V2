from __future__ import annotations

from datetime import datetime

from aidbridge.config import StorageConfig
from aidbridge.models import ApplicantForm, ApplicationCase, DecisionStatus, Document, DocumentType
from aidbridge.pipeline import run_case
from aidbridge.storage import Storage


def test_run_case_agentic_pipeline_returns_report_and_enriched_case(
    tmp_path,
    fixed_submitted_at: datetime,
) -> None:
    paths = {
        "cnic_front": tmp_path / "cnic_front.txt",
        "cnic_back": tmp_path / "cnic_back.txt",
        "utility": tmp_path / "utility.txt",
        "income": tmp_path / "income.txt",
        "medical": tmp_path / "medical.txt",
        "rent": tmp_path / "rent.txt",
    }

    paths["cnic_front"].write_text(
        "Name: Sara Khan\nCNIC: 12345-1234567-1\nAddress: Street 1\n",
        encoding="utf-8",
    )
    paths["cnic_back"].write_text("CNIC: 12345-1234567-1\n", encoding="utf-8")
    paths["utility"].write_text(
        "Bill Name: Sara Khan\nBill Address: Street 1\nDate: 2026-02-14\n",
        encoding="utf-8",
    )
    paths["income"].write_text(
        "Employer: AidBridge\nSalary: 25000\n",
        encoding="utf-8",
    )
    paths["medical"].write_text("Hospital Name: City Care\n", encoding="utf-8")
    paths["rent"].write_text("Address: Street 1\n", encoding="utf-8")

    form = ApplicantForm(
        applicant_id="A-AGENT-1",
        name="Sara Khan",
        cnic="12345-1234567-1",
        phone="03001234567",
        address="Street 1",
        city="Karachi",
        household_size=4,
        family_members_count=4,
        dependents_count=3,
        monthly_income_claimed=12000,
        income_source="daily_wage",
        housing_status="rent",
        monthly_rent_amount=18000,
        aid_category="medical",
        medical_flag=True,
        requested_amount=90000,
        reason_text="Need urgent support for treatment",
        data_processing_consent=True,
        verification_consent=True,
        submitted_at=fixed_submitted_at,
    )

    case = ApplicationCase(
        form=form,
        documents=[
            Document(doc_id="D1", doc_type=DocumentType.CNIC_FRONT, file_path=str(paths["cnic_front"])),
            Document(doc_id="D2", doc_type=DocumentType.CNIC_BACK, file_path=str(paths["cnic_back"])),
            Document(doc_id="D3", doc_type=DocumentType.UTILITY_BILL, file_path=str(paths["utility"])),
            Document(doc_id="D4", doc_type=DocumentType.INCOME_PROOF, file_path=str(paths["income"])),
            Document(doc_id="D5", doc_type=DocumentType.MEDICAL_DOC, file_path=str(paths["medical"])),
            Document(doc_id="D6", doc_type=DocumentType.RENT_AGREEMENT, file_path=str(paths["rent"])),
        ],
    )

    storage = Storage(StorageConfig(backend="memory"))
    report, filled_case = run_case(case=case, storage=storage, available_funds=70000)

    assert report.status == DecisionStatus.AUTO_APPROVE
    assert report.recommended_amount > 0
    assert filled_case.need_score >= 60
    assert filled_case.fraud_score < 40
    assert all(doc.extracted_text is not None for doc in filled_case.documents)
    assert storage.is_duplicate_cnic(form.cnic) is True
