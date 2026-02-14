from __future__ import annotations

from typing import Any

from agents import Agent

from aidbridge.models import AllocationResult, ApplicationCase
from aidbridge.tools.allocation import recommend_allocation, recommend_amount


class AllocatorAgent:
    def __init__(self, max_allocation: float) -> None:
        self.max_allocation = max_allocation
        self.sdk_agent = Agent(
            name="allocator_agent",
            instructions=(
                "Role: Recommend aid amount based on need score, fraud score, "
                "requested amount, and available funds using policy tiers."
            ),
        )

    def run(self, case: ApplicationCase, available_funds: int) -> dict[str, Any]:
        amount, reasons = recommend_amount(
            need_score=int(round(case.need_score)),
            fraud_score=int(round(case.fraud_score)),
            requested_amount=int(round(case.form.requested_amount)),
            available_funds=int(round(available_funds)),
        )
        case.allocation = float(amount)
        case.derived_profile["allocation_reasons"] = reasons

        return {
            "agent": self.sdk_agent.name,
            "recommended_amount": amount,
            "allocation_reasons": reasons,
        }

    # Backward compatibility with old pipeline path.
    def allocate(
        self,
        need_score: float,
        fraud_score: float,
        available_budget: float,
        requested_amount: float | None = None,
    ) -> AllocationResult:
        return recommend_allocation(
            need_score=need_score,
            fraud_score=fraud_score,
            available_budget=available_budget,
            max_allocation=self.max_allocation,
            requested_amount=requested_amount,
        )
