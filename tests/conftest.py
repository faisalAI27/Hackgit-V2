from __future__ import annotations

from datetime import datetime, timezone

import pytest

from aidbridge.config import StorageConfig
from aidbridge.models import ApplicantForm, ApplicationCase, Document, DocumentType
from aidbridge.storage import Storage

FIXED_SUBMITTED_AT_STR = "2026-02-14T00:00:00+00:00"


@pytest.fixture
def fixed_submitted_at() -> datetime:
    return datetime.fromisoformat(FIXED_SUBMITTED_AT_STR).astimezone(timezone.utc)


@pytest.fixture
def fixed_form_low_income_large_family(fixed_submitted_at: datetime) -> ApplicantForm:
    return ApplicantForm(
        applicant_id="A-FIX-LOW",
        name="Sara Khan",
        cnic="12345-1234567-1",
        phone="03001234567",
        address="Street 1, Karachi",
        city="Karachi",
        household_size=6,
        family_members_count=6,
        dependents_count=5,
        monthly_income_claimed=12000,
        income_source="daily_wage",
        housing_status="rent",
        monthly_rent_amount=18000,
        aid_category="food",
        medical_flag=True,
        requested_amount=80000,
        reason_text="Need help for basic food support",
        data_processing_consent=True,
        verification_consent=True,
        submitted_at=fixed_submitted_at,
    )


@pytest.fixture
def fixed_form_high_income_small_family(fixed_submitted_at: datetime) -> ApplicantForm:
    return ApplicantForm(
        applicant_id="A-FIX-HIGH",
        name="Omar Ali",
        cnic="54321-7654321-9",
        phone="03111222333",
        address="House 10, Lahore",
        city="Lahore",
        household_size=2,
        family_members_count=2,
        dependents_count=1,
        monthly_income_claimed=180000,
        income_source="private_job",
        housing_status="own",
        aid_category="other",
        medical_flag=False,
        requested_amount=15000,
        reason_text="Need temporary support",
        data_processing_consent=True,
        verification_consent=True,
        submitted_at=fixed_submitted_at,
    )


@pytest.fixture
def case_with_docs_prefilled_fields(
    fixed_form_low_income_large_family: ApplicantForm,
) -> ApplicationCase:
    return ApplicationCase(
        form=fixed_form_low_income_large_family,
        documents=[
            Document(
                doc_id="DOC-CNIC-F",
                doc_type=DocumentType.CNIC_FRONT,
                file_path="/tmp/cnic-front.txt",
                hash="hash-cnic-front",
                extracted_fields={
                    "name": "Sara Khan",
                    "address": "Street 1, Karachi",
                    "cnic": "12345-1234567-1",
                },
            ),
            Document(
                doc_id="DOC-UTILITY",
                doc_type=DocumentType.UTILITY_BILL,
                file_path="/tmp/utility.txt",
                hash="hash-utility",
                extracted_fields={
                    "bill_name": "Sara Khan",
                    "bill_address": "Street 1, Karachi",
                },
            ),
            Document(
                doc_id="DOC-INCOME",
                doc_type=DocumentType.INCOME_PROOF,
                file_path="/tmp/income.txt",
                hash="hash-income",
                extracted_fields={
                    "salary_amount": 12000,
                    "employer": "AidBridge Pvt Ltd",
                },
            ),
        ],
        derived_profile={},
        risk_signals=[],
        fraud_score=0,
        need_score=0,
        allocation=None,
    )


@pytest.fixture
def dummy_storage() -> Storage:
    return Storage(StorageConfig(backend="memory"))


@pytest.fixture
def available_funds() -> int:
    return 50_000
