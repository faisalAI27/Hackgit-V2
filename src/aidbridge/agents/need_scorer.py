from __future__ import annotations

from typing import Any

from agents import Agent

from aidbridge.models import ApplicationCase, NeedScoreResult
from aidbridge.tools.scoring import compute_need_score, compute_need_score_result


class NeedScorerAgent:
    def __init__(self, poverty_line_monthly_per_person: float) -> None:
        self.poverty_line_monthly_per_person = poverty_line_monthly_per_person
        self.sdk_agent = Agent(
            name="need_scorer_agent",
            instructions=(
                "Role: Score applicant need using a transparent policy rubric. "
                "Use scoring tools and return deterministic score plus explainable reasons."
            ),
        )

    def run(self, case: ApplicationCase) -> dict[str, Any]:
        score, reasons = compute_need_score(case.form)
        case.need_score = float(score)
        case.derived_profile["need_reasons"] = reasons

        return {
            "agent": self.sdk_agent.name,
            "need_score": score,
            "need_reasons": reasons,
        }

    # Backward compatibility with old pipeline path.
    def score(self, applicant: dict[str, Any]) -> NeedScoreResult:
        return compute_need_score_result(applicant)
