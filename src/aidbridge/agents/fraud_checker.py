from __future__ import annotations

from typing import Any

from agents import Agent

from aidbridge.models import ApplicationCase, DocumentData, ValidationFinding
from aidbridge.storage import Storage
from aidbridge.tools.validators import compute_fraud_score, compute_risk_signals, run_checks


class FraudCheckerAgent:
    def __init__(self) -> None:
        self.sdk_agent = Agent(
            name="fraud_checker_agent",
            instructions=(
                "Role: Detect fraud and consistency risks in an application case. "
                "Use validator tools to generate risk signals and deterministic fraud scoring."
            ),
        )

    def run(self, case: ApplicationCase, storage: Storage) -> dict[str, Any]:
        signals = compute_risk_signals(case, storage)
        score = compute_fraud_score(signals)

        case.risk_signals = signals
        case.fraud_score = float(score)

        return {
            "agent": self.sdk_agent.name,
            "risk_signals": signals,
            "fraud_score": score,
        }

    # Backward compatibility with old pipeline path.
    def assess(
        self, applicant: dict[str, Any], documents: list[DocumentData]
    ) -> tuple[list[ValidationFinding], float]:
        return run_checks(applicant, documents)
