from copy import deepcopy
from decimal import Decimal, localcontext

import pytest

from invsqrt_opt.contract import OFFICIAL_INVSQRT_SPEC
from invsqrt_opt.fixed_point import fixed_point_reference
from invsqrt_opt.precision_experiment import (
    RegisterWidth,
    WIDTH_CANDIDATES,
    WidthCandidate,
    _PHASE_ERROR_LIMIT,
    _candidate_check,
    build_input_corpus,
    run_experiment,
    validate_result_document,
)
from invsqrt_opt.reference_math import phase_turns_oracle


def test_precision_limit_uses_contract_description_without_substitution():
    assert OFFICIAL_INVSQRT_SPEC.precision_bits == 24
    assert OFFICIAL_INVSQRT_SPEC.phase_tolerance_description.startswith(
        "2^-24 beta/sqrt(x) turns"
    )
    assert _PHASE_ERROR_LIMIT == Decimal(1) / Decimal(1 << 24)


def test_corpus_is_deterministic_and_covers_required_input_categories():
    first = build_input_corpus(seed=20261203, representative_count=32)
    second = build_input_corpus(seed=20261203, representative_count=32)

    assert first == second
    entries = dict(first)
    assert 1 in entries
    assert OFFICIAL_INVSQRT_SPEC.maximum_input in entries
    assert 2_588_411 in entries
    assert 49_063 in entries
    assert 3_012_415 in entries
    assert 4_094 in entries
    assert any("normalization_or_polynomial_boundary" in why for _, why in first)
    assert any("seeded_interior" in why for _, why in first)
    assert any("p017_or_numerically_difficult_witness" in why for _, why in first)
    assert tuple(value for value, _ in first) == tuple(sorted(entries))


@pytest.mark.parametrize(
    ("input_value", "candidate_index"),
    (
        (1, 0),
        (3, 0),
        (4_094, 1),
        (49_063, 2),
        (3_012_415, 2),
        (3_133_452, 2),
    ),
)
def test_candidate_widths_repack_exact_baseline_register_values(
    input_value, candidate_index
):
    baseline = fixed_point_reference(input_value)
    candidate = WIDTH_CANDIDATES[candidate_index]

    result = _candidate_check(baseline, candidate)

    assert result["width_pass"]
    assert result["overflow_registers"] == []
    assert result["underflow_registers"] == []
    assert result["candidate_output_numerator"] == baseline.result_register
    for width in candidate.narrowed_registers:
        assert result["encoded_register_values"][width.name] < 1 << width.candidate_width


def test_corpus_accuracy_is_checked_against_independent_reference_math():
    document = run_experiment(seed=7, representative_count=4)
    sample = next(
        item for item in document["raw_results"] if item["input"] == 2_588_411
    )
    oracle = phase_turns_oracle(2_588_411, precision=70)
    with localcontext() as context:
        context.prec = 70
        baseline_phase = Decimal(sample["baseline_output_numerator"]) / Decimal(
            sample["phase_denominator"]
        )

    assert Decimal(sample["oracle_phase_turns"]) == oracle
    with localcontext() as context:
        context.prec = 70
        assert abs(baseline_phase - oracle) == Decimal(
            sample["baseline_absolute_error_turns"]
        )
    for candidate_result in sample["candidate_results"].values():
        assert candidate_result["candidate_output_numerator"] == (
            sample["baseline_output_numerator"]
        )
    validate_result_document(document)


def test_experiment_results_are_reproducible():
    first = run_experiment(seed=81, representative_count=8)
    second = run_experiment(seed=81, representative_count=8)

    assert first == second


def test_result_validator_rejects_candidate_output_tampering():
    document = run_experiment(seed=13, representative_count=2)
    corrupted = deepcopy(document)
    corrupted["raw_results"][0]["candidate_results"][
        WIDTH_CANDIDATES[0].candidate_id
    ]["candidate_output_numerator"] += 1

    with pytest.raises(ValueError, match="differs from baseline"):
        validate_result_document(corrupted)


def test_result_validator_rejects_summary_tampering():
    document = run_experiment(seed=17, representative_count=2)
    corrupted = deepcopy(document)
    corrupted["summary"]["candidates"][
        WIDTH_CANDIDATES[0].candidate_id
    ]["overflow_count"] += 1

    with pytest.raises(ValueError, match="Overflow count mismatch"):
        validate_result_document(corrupted)


def test_candidate_configurations_match_p017_width_findings():
    assert [candidate.candidate_id for candidate in WIDTH_CANDIDATES] == [
        "C01_COEFFICIENT_WORDS",
        "C02_COEFFICIENTS_AND_HORNER",
        "C03_COEFFICIENTS_HORNER_PRODUCT",
    ]
    assert [candidate.total_width_reduction for candidate in WIDTH_CANDIDATES] == [
        4,
        6,
        7,
    ]
    assert WIDTH_CANDIDATES[-1].narrowed_registers[-1].candidate_width == 29


def test_candidate_width_overflow_is_reported_without_publishing_output():
    candidate = WidthCandidate(
        "TEST_TOO_NARROW",
        "Deliberately invalid width for overflow-path validation.",
        (
            RegisterWidth(
                name="coefficient_c1",
                baseline_width=17,
                candidate_width=1,
                fractional_bits=17,
                scale="integer / 2^17",
                rationale="Test-only width that cannot hold the baseline value.",
            ),
        ),
    )

    result = _candidate_check(fixed_point_reference(1), candidate)

    assert result["overflow_registers"] == ["coefficient_c1"]
    assert result["underflow_registers"] == []
    assert result["candidate_output_numerator"] is None
    assert result["width_pass"] is False
