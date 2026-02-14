from __future__ import annotations

from aidbridge.models import ApplicationCase
from aidbridge.storage import Storage
from aidbridge.tools.validators import compute_fraud_score, compute_risk_signals


def test_name_mismatch_between_form_and_utility_triggers_signal(
    case_with_docs_prefilled_fields: ApplicationCase,
    dummy_storage: Storage,
) -> None:
    case = case_with_docs_prefilled_fields.model_copy(deep=True)
    case.documents[1].extracted_fields["bill_name"] = "Different Person"

    signals = compute_risk_signals(case, dummy_storage)

    assert (
        "NAME_MISMATCH_FORM_UTILITY" in signals
    ), f"Expected NAME_MISMATCH_FORM_UTILITY in signals, got {signals}."


def test_address_mismatch_triggers_signal(
    case_with_docs_prefilled_fields: ApplicationCase,
    dummy_storage: Storage,
) -> None:
    case = case_with_docs_prefilled_fields.model_copy(deep=True)
    case.documents[1].extracted_fields["bill_address"] = "Another Address"

    signals = compute_risk_signals(case, dummy_storage)

    assert (
        "ADDRESS_MISMATCH_FORM_UTILITY" in signals
    ), f"Expected ADDRESS_MISMATCH_FORM_UTILITY in signals, got {signals}."


def test_claimed_income_zero_but_salary_proof_positive_triggers_signal(
    case_with_docs_prefilled_fields: ApplicationCase,
    dummy_storage: Storage,
) -> None:
    case = case_with_docs_prefilled_fields.model_copy(
        deep=True,
        update={"form": case_with_docs_prefilled_fields.form.model_copy(update={"monthly_income_claimed": 0})},
    )
    case.documents[2].extracted_fields["salary_amount"] = 25000

    signals = compute_risk_signals(case, dummy_storage)

    assert (
        "CLAIMED_INCOME_ZERO_BUT_PROOF_POSITIVE" in signals
    ), f"Expected CLAIMED_INCOME_ZERO_BUT_PROOF_POSITIVE in signals, got {signals}."


def test_fraud_score_increases_with_more_signals() -> None:
    low_signal_set = ["NAME_MISMATCH_FORM_UTILITY"]
    high_signal_set = [
        "NAME_MISMATCH_FORM_UTILITY",
        "ADDRESS_MISMATCH_FORM_UTILITY",
        "DOC_HASH_REUSED",
    ]

    low_score = compute_fraud_score(low_signal_set)
    high_score = compute_fraud_score(high_signal_set)

    assert (
        high_score > low_score
    ), f"Expected fraud score to increase with more signals ({low_score=} vs {high_score=})."


def test_fraud_score_is_capped_between_0_and_100() -> None:
    oversized_signal_set = [
        "DUPLICATE_CNIC",
        "DUPLICATE_PHONE",
        "DOC_HASH_REUSED",
        "NAME_MISMATCH_FORM_CNIC",
        "NAME_MISMATCH_FORM_UTILITY",
        "NAME_MISMATCH_CNIC_UTILITY",
        "ADDRESS_MISMATCH_FORM_UTILITY",
        "ADDRESS_MISMATCH_CNIC_UTILITY",
        "CLAIMED_INCOME_ZERO_BUT_PROOF_POSITIVE",
        "REQUESTED_AMOUNT_DISPROPORTIONATE_TO_INCOME",
    ]

    score = compute_fraud_score(oversized_signal_set)

    assert 0 <= score <= 100, f"Fraud score must be capped to [0, 100], got {score}."
    assert score == 100, f"Expected deterministic cap at 100 for full weighted signal set, got {score}."
