from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agents import Agent

from aidbridge.agents.allocator import AllocatorAgent
from aidbridge.agents.doc_extractor import DocumentExtractorAgent
from aidbridge.agents.fraud_checker import FraudCheckerAgent
from aidbridge.agents.need_scorer import NeedScorerAgent
from aidbridge.config import Settings
from aidbridge.models import (
    ApplicantForm,
    ApplicationCase,
    DecisionReport,
    Document,
    DocumentType,
)
from aidbridge.storage import Storage
from aidbridge.tools.explain import build_decision_report, build_explanation


class OrchestratorAgent:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.extractor = DocumentExtractorAgent()
        self.fraud_checker = FraudCheckerAgent()
        self.need_scorer = NeedScorerAgent(settings.poverty_line_monthly_per_person)
        self.allocator = AllocatorAgent(settings.max_allocation)
        self.sdk_agent = Agent(
            name="orchestrator_agent",
            instructions=(
                "Role: Coordinate document extraction, fraud checks, need scoring, and "
                "allocation to produce a final decision report."
            ),
        )

    def run_case(
        self,
        case: ApplicationCase,
        storage: Storage,
        available_funds: int,
    ) -> tuple[DecisionReport, ApplicationCase]:
        self.extractor.run(case)
        self.fraud_checker.run(case, storage)
        self.need_scorer.run(case)
        self.allocator.run(case, available_funds)

        report = build_decision_report(case, available_funds)

        storage.save_case(case)
        return report, case

    # Backward-compatible path used by existing CLI/pipeline sample flow.
    def run_one(
        self,
        applicant: dict[str, Any],
        doc_paths: list[str | Path],
        available_budget: float,
    ) -> DecisionReport:
        extracted_docs = self.extractor.extract(doc_paths)
        findings, fraud_score = self.fraud_checker.assess(applicant, extracted_docs)
        need_result = self.need_scorer.score(applicant)
        allocation = self.allocator.allocate(
            need_score=need_result.score,
            fraud_score=fraud_score,
            available_budget=available_budget,
            requested_amount=float(applicant.get("requested_amount", 0) or 0) or None,
        )

        explanation = build_explanation(
            applicant_id=str(applicant.get("id", "unknown")),
            findings=findings,
            fraud_score=fraud_score,
            need_score=need_result,
            allocation=allocation,
        )

        return DecisionReport(
            applicant_id=str(applicant.get("id", "unknown")),
            findings=findings,
            fraud_score=fraud_score,
            need_score=need_result,
            allocation=allocation,
            explanation=explanation,
            extracted_documents=extracted_docs,
        )


def make_case_from_legacy_input(
    applicant: dict[str, Any],
    doc_paths: list[str | Path],
) -> ApplicationCase:
    monthly_income = float(
        applicant.get("monthly_income_claimed", applicant.get("monthly_income", 0)) or 0
    )
    default_requested_amount = max(1000.0, round(monthly_income * 6, 2))

    housing_status = str(applicant.get("housing_status", "rent")).strip().lower()
    if housing_status not in {"rent", "own", "temporary"}:
        housing_status = "rent"

    household_size = int(
        applicant.get(
            "household_size",
            applicant.get("family_members_count", max(1, int(applicant.get("dependents", 0) or 0) + 1)),
        )
        or 1
    )
    dependents_count = max(
        0,
        int(applicant.get("dependents_count", applicant.get("dependents", 0)) or 0),
    )

    form = ApplicantForm.model_construct(
        applicant_id=str(applicant.get("applicant_id") or applicant.get("id") or "unknown"),
        name=str(applicant.get("name") or applicant.get("full_name") or "unknown"),
        cnic=str(applicant.get("cnic") or applicant.get("national_id") or "00000-0000000-0"),
        phone=str(applicant.get("phone") or ""),
        address=str(applicant.get("address") or ""),
        city=str(applicant.get("city") or ""),
        household_size=household_size,
        family_members_count=int(applicant.get("family_members_count", household_size) or household_size),
        dependents_count=dependents_count,
        monthly_income_claimed=monthly_income,
        dependents=dependents_count,
        income_source=str(applicant.get("income_source", "other")).strip().lower(),
        housing_status=housing_status,
        monthly_rent_amount=float(applicant.get("monthly_rent_amount", 0) or 0),
        aid_category=str(applicant.get("aid_category", "other")).strip().lower(),
        medical_flag=bool(applicant.get("medical_flag", applicant.get("urgent_medical", False))),
        requested_amount=float(applicant.get("requested_amount", default_requested_amount) or 0),
        reason_text=str(applicant.get("reason_text", "")),
        data_processing_consent=bool(applicant.get("data_processing_consent", False)),
        verification_consent=bool(applicant.get("verification_consent", False)),
        submitted_at=applicant.get("submitted_at") or datetime.now(timezone.utc),
    )

    def infer_doc_type(path: str | Path) -> DocumentType:
        name = Path(path).name.lower()
        if "cnic_back" in name or "id_back" in name:
            return DocumentType.CNIC_BACK
        if "cnic" in name or "_id" in name or "identity" in name:
            return DocumentType.CNIC_FRONT
        if "bill" in name or "utility" in name:
            return DocumentType.UTILITY_BILL
        if "income" in name or "salary" in name:
            return DocumentType.INCOME_PROOF
        if "school" in name or "fee" in name:
            return DocumentType.SCHOOL_FEE_SLIP
        if "medical" in name or "hospital" in name:
            return DocumentType.MEDICAL_DOC
        if "rent" in name or "lease" in name:
            return DocumentType.RENT_AGREEMENT
        return DocumentType.OTHER

    documents = [
        Document(
            doc_id=Path(path).stem,
            doc_type=infer_doc_type(path),
            file_path=str(path),
        )
        for path in doc_paths
    ]

    return ApplicationCase(form=form, documents=documents)
