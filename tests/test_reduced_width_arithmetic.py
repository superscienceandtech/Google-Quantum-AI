from dataclasses import replace

import pytest

from invsqrt_opt.fixed_point import FixedPointPrecision, fixed_point_reference
from invsqrt_opt.precision_experiment import WIDTH_CANDIDATES
from invsqrt_opt.reduced_width_arithmetic import (
    ArithmeticFailure,
    candidate_by_id,
    evaluate_reduced_width,
    store_unsigned,
    truncated_product,
    unsigned_subtract,
)


@pytest.mark.parametrize(
    ("candidate_id", "input_value"),
    [
        (candidate.candidate_id, value)
        for candidate in WIDTH_CANDIDATES
        for value in (1, 3, 4_094, 49_063, 65_534, 1_048_575, 2_588_411, 3_012_415, 3_133_452)
    ],
)
def test_genuine_candidate_pipeline_matches_baseline_on_witnesses(
    candidate_id, input_value
):
    baseline = fixed_point_reference(input_value)
    candidate = evaluate_reduced_width(
        input_value,
        candidate_by_id(candidate_id),
    )

    assert candidate.phase_turns_numerator == baseline.phase_turns_numerator
    assert candidate.phase_turns_denominator == baseline.phase_turns_denominator
    assert candidate.coefficient_integers == baseline.coefficient_integers
    assert candidate.horner_registers == baseline.horner_registers
    assert candidate.square_register == baseline.square_register
    assert candidate.product_register == baseline.product_register
    assert candidate.correction_register == baseline.correction_register


def test_candidate_trace_records_values_with_exact_reduced_widths():
    candidate = candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")
    result = evaluate_reduced_width(3_012_415, candidate)
    configured = {
        register.name: register.candidate_width
        for register in candidate.narrowed_registers
    }

    assert {name: width for name, _, width in result.narrowed_register_values} == configured
    assert all(value < 1 << width for _, value, width in result.narrowed_register_values)
    assert result.product_register < 1 << configured["mantissa_product"]


@pytest.mark.parametrize("value", [0, 7])
def test_unsigned_storage_accepts_exact_boundaries(value):
    assert store_unsigned(value, 3, stage="test") == value


def test_unsigned_storage_reports_overflow_and_underflow_without_wrapping():
    with pytest.raises(ArithmeticFailure, match="overflow") as overflow:
        store_unsigned(8, 3, stage="test")
    assert overflow.value.kind == "overflow"

    with pytest.raises(ArithmeticFailure, match="underflow") as underflow:
        store_unsigned(-1, 3, stage="test")
    assert underflow.value.kind == "underflow"


def test_unsigned_subtract_detects_negative_and_baseline_positive_guard():
    with pytest.raises(ArithmeticFailure) as underflow:
        unsigned_subtract(2, 3, 4, stage="subtract")
    assert underflow.value.kind == "underflow"

    with pytest.raises(ArithmeticFailure) as zero_result:
        unsigned_subtract(2, 2, 4, stage="horner", require_positive=True)
    assert zero_result.value.kind == "arithmetic"

    assert unsigned_subtract(7, 3, 3, stage="subtract") == 4


def test_truncated_product_discards_low_bits_without_rounding():
    result = truncated_product(
        ((1, -1),),
        operand=5,
        output_fraction_bits=0,
        operand_fraction_bits=0,
        register_width=3,
        stage="test_product",
    )

    assert result == 2


def test_product_register_width_is_enforced_during_accumulation():
    with pytest.raises(ArithmeticFailure) as failure:
        truncated_product(
            ((1, 0),),
            operand=8,
            output_fraction_bits=0,
            operand_fraction_bits=0,
            register_width=3,
            stage="narrow_product",
        )
    assert failure.value.kind == "overflow"
    assert failure.value.stage == "narrow_product.row[0]"


def test_narrowed_coefficient_table_preserves_baseline_rounding_values():
    expected_cases = (
        (131064, 65025, 43596, 19499),
        (107018, 35568, 16720, 5866),
        (92676, 22990, 7707, 1724),
        (75673, 12575, 2956, 518),
    )
    assert FixedPointPrecision().coefficient_table() == expected_cases
    candidate = evaluate_reduced_width(
        1, candidate_by_id("C01_COEFFICIENT_WORDS")
    )
    assert candidate.coefficient_integers == expected_cases[0]


def test_mutated_too_narrow_candidate_fails_instead_of_widening():
    original = candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")
    narrowed_product = replace(
        original.narrowed_registers[-1],
        candidate_width=1,
        rationale="Test-only width that cannot hold the product.",
    )
    candidate = replace(
        original,
        narrowed_registers=original.narrowed_registers[:-1]
        + (narrowed_product,),
    )

    with pytest.raises(ArithmeticFailure) as failure:
        evaluate_reduced_width(1, candidate)

    assert failure.value.kind == "overflow"
    assert failure.value.stage.startswith("mantissa_product")
