from __future__ import annotations

from datetime import datetime

from aidbridge.config import StorageConfig
from aidbridge.models import ApplicantForm, ApplicationCase
from aidbridge.storage import Storage, compute_file_hash


def _make_case(submitted_at: datetime, cnic: str = "12345-1234567-1") -> ApplicationCase:
    form = ApplicantForm(
        applicant_id="A-900",
        name="Storage Test",
        cnic=cnic,
        phone="03001234567",
        address="Test Street",
        city="Karachi",
        household_size=3,
        family_members_count=3,
        dependents_count=2,
        monthly_income_claimed=1000,
        income_source="daily_wage",
        housing_status="rent",
        monthly_rent_amount=1000,
        aid_category="food",
        medical_flag=False,
        requested_amount=1500,
        reason_text="Food support required",
        data_processing_consent=True,
        verification_consent=True,
        submitted_at=submitted_at,
    )
    return ApplicationCase(
        form=form,
        documents=[],
        derived_profile={},
        risk_signals=[],
        fraud_score=12,
        need_score=65,
        allocation=1200,
    )


def test_storage_memory_duplicate_cnic_and_lookup(fixed_submitted_at: datetime) -> None:
    storage = Storage(StorageConfig(backend="memory"))
    case = _make_case(submitted_at=fixed_submitted_at)

    case_id = storage.save_case(case)

    assert case_id
    assert storage.is_duplicate_cnic(case.form.cnic) is True

    summaries = storage.find_by_cnic(case.form.cnic)
    assert len(summaries) == 1
    assert summaries[0]["applicant_id"] == case.form.applicant_id


def test_storage_sqlite_doc_hash_tracking(tmp_path) -> None:
    db_path = tmp_path / "aidbridge_test.db"
    storage = Storage(StorageConfig(backend="sqlite", sqlite_path=str(db_path)))

    digest = "abc123hash"
    assert storage.is_doc_hash_seen(digest) is False

    storage.store_doc_hash(digest, doc_id="DOC-1", applicant_id="A-1")

    assert storage.is_doc_hash_seen(digest) is True
    storage.close()


def test_compute_file_hash_returns_sha256(tmp_path) -> None:
    file_path = tmp_path / "doc.txt"
    file_path.write_text("hello aidbridge", encoding="utf-8")

    digest = compute_file_hash(file_path)

    assert isinstance(digest, str)
    assert len(digest) == 64
    assert compute_file_hash(tmp_path / "missing.txt") is None
