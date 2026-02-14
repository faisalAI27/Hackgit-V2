from __future__ import annotations

from aidbridge.models import ApplicantForm
from aidbridge.tools.scoring import compute_need_score


def test_need_score_is_bounded_0_to_100(
    fixed_form_low_income_large_family: ApplicantForm,
) -> None:
    score, reasons = compute_need_score(fixed_form_low_income_large_family)

    assert 0 <= score <= 100, f"Need score must be between 0 and 100, got {score}."
    assert reasons, "Expected non-empty reasons for low-income high-need applicant."


def test_low_income_large_family_scores_higher_than_high_income_small_family(
    fixed_form_low_income_large_family: ApplicantForm,
    fixed_form_high_income_small_family: ApplicantForm,
) -> None:
    low_score, _ = compute_need_score(fixed_form_low_income_large_family)
    high_score, _ = compute_need_score(fixed_form_high_income_small_family)

    assert (
        low_score > high_score
    ), f"Expected low-income case ({low_score}) to score higher than high-income case ({high_score})."


def test_medical_flag_increases_need_score(
    fixed_form_low_income_large_family: ApplicantForm,
) -> None:
    without_medical = fixed_form_low_income_large_family.model_copy(update={"medical_flag": False})

    with_medical_score, _ = compute_need_score(fixed_form_low_income_large_family)
    without_medical_score, _ = compute_need_score(without_medical)

    assert (
        with_medical_score > without_medical_score
    ), "Expected medical_flag=True to increase need score."


def test_need_score_reasons_include_expected_keywords(
    fixed_form_low_income_large_family: ApplicantForm,
) -> None:
    _score, reasons = compute_need_score(fixed_form_low_income_large_family)
    reason_text = " ".join(reasons).lower()

    assert reasons, "Expected at least one scoring reason."
    assert "income" in reason_text, f"Expected income-related reason, got: {reasons}"
    assert "depend" in reason_text, f"Expected dependents-related reason, got: {reasons}"
    assert "medical" in reason_text, f"Expected medical-related reason, got: {reasons}"
