from __future__ import annotations

from pathlib import Path
from typing import Any

from aidbridge.agents.orchestrator import OrchestratorAgent
from aidbridge.config import Settings
from aidbridge.intake_validation import IntakeValidationError, validate_intake
from aidbridge.models import ApplicationCase, DecisionReport, DecisionStatus
from aidbridge.storage import Storage, load_applicants


def _build_validation_failure_report(
    case: ApplicationCase,
    errors: list[str],
) -> DecisionReport:
    return DecisionReport(
        status=DecisionStatus.REQUEST_MORE_INFO,
        fraud_score=0.0,
        need_score=0.0,
        recommended_amount=0.0,
        reasons=["Intake validation failed", *errors],
        next_steps=["Resolve intake validation errors and resubmit"],
        applicant_id=case.form.applicant_id,
    )


def run_case(
    case: ApplicationCase,
    storage: Storage,
    available_funds: int,
    settings: Settings | None = None,
) -> tuple[DecisionReport, ApplicationCase]:
    """Run a full agentic case pipeline and return report + enriched case."""
    try:
        validate_intake(case)
    except IntakeValidationError as exc:
        return _build_validation_failure_report(case, exc.errors), case

    orchestrator = OrchestratorAgent(settings or Settings.from_env())
    return orchestrator.run_case(case=case, storage=storage, available_funds=available_funds)


class AidBridgePipeline:
    def __init__(self, settings: Settings | None = None, storage: Storage | None = None) -> None:
        self.settings = settings or Settings.from_env()
        self.orchestrator = OrchestratorAgent(self.settings)
        self.storage = storage or Storage(self.settings.storage)

    def run_case(
        self,
        case: ApplicationCase,
        storage: Storage | None = None,
        available_funds: int | None = None,
    ) -> tuple[DecisionReport, ApplicationCase]:
        try:
            validate_intake(case)
        except IntakeValidationError as exc:
            return _build_validation_failure_report(case, exc.errors), case

        funds = int(round(self.settings.starting_budget if available_funds is None else available_funds))
        backend = storage or self.storage
        return self.orchestrator.run_case(case=case, storage=backend, available_funds=funds)

    def run_applicant(
        self,
        applicant: dict[str, Any],
        doc_paths: list[str | Path],
        available_budget: float,
    ) -> DecisionReport:
        return self.orchestrator.run_one(applicant, doc_paths, available_budget)

    def run_batch(
        self,
        applicants: list[dict[str, Any]],
        docs_base_dir: str | Path,
        starting_budget: float | None = None,
    ) -> list[DecisionReport]:
        remaining_budget = self.settings.starting_budget if starting_budget is None else starting_budget
        docs_base = Path(docs_base_dir)

        reports: list[DecisionReport] = []
        for applicant in applicants:
            relative_docs = applicant.get("documents", [])
            doc_paths = [docs_base / rel_path for rel_path in relative_docs]
            report = self.run_applicant(applicant, doc_paths, remaining_budget)
            remaining_budget = max(0.0, round(remaining_budget - report.allocation.amount, 2))
            reports.append(report)

        return reports

    def run_from_files(
        self,
        applicants_path: str | Path,
        docs_base_dir: str | Path,
        starting_budget: float | None = None,
    ) -> list[DecisionReport]:
        applicants = load_applicants(applicants_path)
        return self.run_batch(
            applicants=applicants,
            docs_base_dir=docs_base_dir,
            starting_budget=starting_budget,
        )
