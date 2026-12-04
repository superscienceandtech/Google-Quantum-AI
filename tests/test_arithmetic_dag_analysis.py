from __future__ import annotations

from decimal import Decimal, localcontext

import pytest

from invsqrt_opt.arithmetic_dag_analysis import (
    _PRECISION_LIMIT,
    _stage_values,
    build_result,
    evaluate_c04_ops,
    operation_inventory,
    render_report,
)
from invsqrt_opt.reduced_width_arithmetic import (
    candidate_by_id,
    evaluate_reduced_width,
)
from invsqrt_opt.reference_math import phase_turns_oracle


@pytest.mark.parametrize(
    "value",
    [
        1,
        2,
        3,
        4,
        7,
        8,
        15,
        16,
        31,
        32,
        131_071,
        131_072,
        1_234_567,
        3_133_451,
        3_133_452,
    ],
)
def test_c04_ops_matches_c03_all_stages(value: int) -> None:
    c03 = evaluate_reduced_width(
        value, candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")
    )
    c04 = evaluate_c04_ops(value)

    assert _stage_values(c04) == _stage_values(c03)
    assert c04.phase_turns_numerator == c03.phase_turns_numerator
    with localcontext() as context:
        context.prec = 70
        estimate = Decimal(c04.phase_turns_numerator) / Decimal(
            c04.phase_turns_denominator
        )
        oracle = phase_turns_oracle(value, precision=70)
        assert abs(estimate - oracle) / oracle <= _PRECISION_LIMIT


def test_operation_inventory_reports_exact_cse_savings() -> None:
    c03 = operation_inventory("C03")["counts_per_input"]
    c04 = operation_inventory("C04_OPS")["counts_per_input"]

    assert c03["normalized_bit_extractions"] == 38
    assert c04["normalized_bit_extractions"] == 22
    assert c03["coefficient_bit_extractions"] == c04["coefficient_bit_extractions"]
    assert c03["all_bit_extractions"] == 55
    assert c04["all_bit_extractions"] == 39
    assert c03["bit_extraction_shifts"] - c04["bit_extraction_shifts"] == 16
    assert c03["bit_extraction_masks"] - c04["bit_extraction_masks"] == 16
    assert c03["row_scaling_shifts"] == c04["row_scaling_shifts"] == 81
    assert (
        c03["total_multiplication_operators"]
        == c04["total_multiplication_operators"]
        == 82
    )
    assert (
        c03["python_multiplication_operators_for_boolean_gating"]
        == c04["python_multiplication_operators_for_boolean_gating"]
    )
    assert (
        c03["total_addition_subtraction_operators"]
        == c04["total_addition_subtraction_operators"]
    )
    assert c03["constant_multiplications"] == c04["constant_multiplications"] == 1


def test_result_and_report_render_deterministically() -> None:
    full_domain = {
        "classification": "EXHAUSTIVE_COMPUTATIONAL_TESTING",
        "minimum_inclusive": 1,
        "maximum_inclusive": 3_133_452,
        "inputs_evaluated": 3_133_452,
        "successful_candidate_pairs": 3_133_452,
        "arithmetic_failure_count": 0,
        "overflow_count": 0,
        "underflow_count": 0,
        "intermediate_stage_mismatch_count": 0,
        "output_mismatch_count": 0,
        "precision_violation_count": 0,
        "maximum_absolute_phase_error_turns": "0",
        "maximum_absolute_error_input": 1,
        "maximum_relative_phase_error": "0",
        "maximum_relative_error_input": 1,
        "relative_error_limit": str(_PRECISION_LIMIT),
        "precision_margin": str(_PRECISION_LIMIT),
        "rms_absolute_phase_error_turns": "0",
        "rms_relative_phase_error": "0",
        "failure_examples": [],
        "candidate_pass": True,
    }
    timing = {
        "corpus_name": "test corpus",
        "input_count": 1,
        "warmup_policy": "one warm-up",
        "repetitions": 3,
        "candidates": {
            "C03": {
                "raw_seconds": [1.0, 1.1, 0.9],
                "median_seconds": 1.0,
                "range_seconds": 0.2,
                "inputs_per_second_median": 1.0,
            },
            "C04_OPS": {
                "raw_seconds": [0.8, 0.9, 0.7],
                "median_seconds": 0.8,
                "range_seconds": 0.2,
                "inputs_per_second_median": 1.25,
            },
        },
    }
    result = build_result(
        full_domain,
        timing,
        {"source.py": "abc"},
        {"input.json": "def"},
    )

    assert [
        stage["stage"] for stage in result["arithmetic_dag"]["stage_contracts"]
    ] == [
        "normalize",
        "decode_and_select",
        "coefficient_lookup_and_delta",
        "horner",
        "square",
        "mantissa_product",
        "newton_correction",
        "newton_result_and_denormalize",
    ]
    assert render_report(result) == render_report(result)
