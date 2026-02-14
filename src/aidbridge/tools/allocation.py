from __future__ import annotations

from aidbridge.models import AllocationResult


def _to_non_negative_int(value: int | float) -> int:
    try:
        parsed = int(round(float(value)))
    except (TypeError, ValueError):
        return 0
    return max(0, parsed)


def _tier_ratio(need_score: int) -> tuple[float, str]:
    if need_score >= 80:
        return 1.0, "High need tier (up to 100% of requested amount)"
    if need_score >= 60:
        return 0.7, "Medium-high need tier (up to 70% of requested amount)"
    if need_score >= 40:
        return 0.4, "Moderate need tier (up to 40% of requested amount)"

    # Low-need band gets a sliding 0-20% share.
    ratio = max(0.0, min(0.2, (need_score / 40.0) * 0.2))
    return ratio, "Low need tier (0-20% of requested amount)"


def recommend_amount(
    need_score: int,
    fraud_score: int,
    requested_amount: int,
    available_funds: int,
) -> tuple[int, list[str]]:
    """Policy-based allocation recommendation with deterministic explanations."""
    need = _to_non_negative_int(need_score)
    fraud = _to_non_negative_int(fraud_score)
    requested = _to_non_negative_int(requested_amount)
    available = _to_non_negative_int(available_funds)

    reasons: list[str] = []

    if available <= 0:
        return 0, ["No available funds"]

    if requested <= 0:
        return 0, ["No requested amount"]

    if fraud >= 70:
        return 0, ["High fraud risk"]

    ratio, tier_reason = _tier_ratio(need)
    reasons.append(tier_reason)

    proposed = int(round(requested * ratio))
    capped = min(proposed, available)

    if capped < proposed:
        reasons.append("Capped by available funds")

    if capped == 0 and need < 40:
        reasons.append("Low need score")

    return capped, reasons


def recommend_allocation(
    need_score: float,
    fraud_score: float,
    available_budget: float,
    max_allocation: float,
    requested_amount: float | None = None,
) -> AllocationResult:
    """Backward-compatible wrapper used by the existing pipeline."""
    requested = max_allocation if requested_amount is None else requested_amount
    amount, reasons = recommend_amount(
        need_score=_to_non_negative_int(need_score),
        fraud_score=_to_non_negative_int(fraud_score),
        requested_amount=_to_non_negative_int(requested),
        available_funds=_to_non_negative_int(available_budget),
    )

    if fraud_score >= 70:
        priority = "hold"
    elif need_score >= 75:
        priority = "high"
    elif need_score >= 40:
        priority = "medium"
    else:
        priority = "low"

    return AllocationResult(
        amount=float(amount),
        priority=priority,
        reason_codes=reasons,
    )
