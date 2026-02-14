from __future__ import annotations

from datetime import datetime

from aidbridge.agents.allocator import AllocatorAgent
from aidbridge.agents.doc_extractor import DocumentExtractorAgent
from aidbridge.agents.fraud_checker import FraudCheckerAgent
from aidbridge.agents.need_scorer import NeedScorerAgent
from aidbridge.config import StorageConfig
from aidbridge.models import ApplicantForm, ApplicationCase
from aidbridge.storage import Storage


def _case(submitted_at: datetime) -> ApplicationCase:
    return ApplicationCase(
        form=ApplicantForm(
            applicant_id="A-SDK-1",
            name="SDK User",
            cnic="12345-1234567-1",
            phone="03000000000",
            address="Street 1",
            city="Lahore",
            household_size=3,
            family_members_count=3,
            dependents_count=2,
            monthly_income_claimed=20000,
            income_source="private_job",
            housing_status="own",
            aid_category="other",
            medical_flag=False,
            requested_amount=15000,
            reason_text="Need short-term support",
            data_processing_consent=True,
            verification_consent=True,
            submitted_at=submitted_at,
        ),
        documents=[],
    )


def test_specialist_agents_return_structured_dict_outputs(fixed_submitted_at: datetime) -> None:
    case = _case(submitted_at=fixed_submitted_at)
    storage = Storage(StorageConfig(backend="memory"))

    doc_agent = DocumentExtractorAgent()
    fraud_agent = FraudCheckerAgent()
    need_agent = NeedScorerAgent(poverty_line_monthly_per_person=1200)
    alloc_agent = AllocatorAgent(max_allocation=5000)

    doc_out = doc_agent.run(case)
    fraud_out = fraud_agent.run(case, storage)
    need_out = need_agent.run(case)
    alloc_out = alloc_agent.run(case, available_funds=10000)

    assert doc_agent.sdk_agent.name == "doc_extractor_agent"
    assert fraud_agent.sdk_agent.name == "fraud_checker_agent"
    assert need_agent.sdk_agent.name == "need_scorer_agent"
    assert alloc_agent.sdk_agent.name == "allocator_agent"

    assert isinstance(doc_out, dict)
    assert isinstance(fraud_out, dict)
    assert isinstance(need_out, dict)
    assert isinstance(alloc_out, dict)
