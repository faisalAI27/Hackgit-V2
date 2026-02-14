from __future__ import annotations

from aidbridge.tools.allocation import recommend_amount


def test_high_fraud_blocks_allocation() -> None:
    amount, reasons = recommend_amount(
        need_score=90,
        fraud_score=70,
        requested_amount=20000,
        available_funds=50000,
    )

    assert amount == 0, f"Expected zero allocation for fraud_score>=70, got {amount}."
    assert reasons == ["High fraud risk"], f"Expected high-fraud reason, got {reasons}."


def test_high_need_tier_recommends_more_than_medium_need_tier() -> None:
    high_amount, _ = recommend_amount(
        need_score=85,
        fraud_score=10,
        requested_amount=20000,
        available_funds=50000,
    )
    medium_amount, _ = recommend_amount(
        need_score=65,
        fraud_score=10,
        requested_amount=20000,
        available_funds=50000,
    )

    assert (
        high_amount > medium_amount
    ), f"Expected high-need recommendation > medium-need recommendation ({high_amount=} {medium_amount=})."


def test_recommended_amount_never_exceeds_requested_amount() -> None:
    amount, _ = recommend_amount(
        need_score=95,
        fraud_score=0,
        requested_amount=12000,
        available_funds=50000,
    )

    assert amount <= 12000, f"Allocation must not exceed requested amount, got {amount}."


def test_recommended_amount_never_exceeds_available_funds() -> None:
    amount, reasons = recommend_amount(
        need_score=85,
        fraud_score=0,
        requested_amount=20000,
        available_funds=5000,
    )

    assert amount <= 5000, f"Allocation must not exceed available funds, got {amount}."
    assert "Capped by available funds" in reasons, f"Expected cap reason in {reasons}."
