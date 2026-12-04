from copy import deepcopy
from decimal import Decimal

import pytest

from invsqrt_opt.contract import OFFICIAL_INVSQRT_SPEC, validate_input
from invsqrt_opt.full_domain_validation import (
    RESULT_PATH,
    _candidate_accumulator,
    _finalize_candidate,
    _update_extrema,
    deterministic_content,
    validate_result_document,
    valid_domain_inputs,
)
from invsqrt_opt.precision_experiment import WIDTH_CANDIDATES
from invsqrt_opt.reduced_width_arithmetic import (
    ArithmeticFailure,
    candidate_by_id,
    evaluate_reduced_width,
    store_unsigned,
    truncated_product,
)


def test_documented_domain_is_inclusive_integer_domain_and_excludes_zero():
    domain = valid_domain_inputs()

    assert domain.start == 1
    assert domain.stop == 3_133_453
    assert len(domain) == 3_133_452
    assert domain[0] == OFFICIAL_INVSQRT_SPEC.minimum_input
    assert domain[-1] == OFFICIAL_INVSQRT_SPEC.maximum_input
    assert validate_input(domain[0]) == domain[0]
    assert validate_input(domain[-1]) == domain[-1]
    with pytest.raises(ValueError):
        validate_input(0)
    with pytest.raises(ValueError):
        validate_input(1.0)


def test_full_domain_validation_rejects_partial_ranges():
    from invsqrt_opt.full_domain_validation import run_validation

    with pytest.raises(ValueError, match="complete documented input domain"):
        run_validation(minimum_input=1, maximum_input=2)


@pytest.mark.parametrize(
    "candidate",
    WIDTH_CANDIDATES,
)
def test_candidate_outputs_all_width_constrained_stages(candidate):
    result = evaluate_reduced_width(3_012_415, candidate)
    configured = {
        item.name: item.candidate_width
        for item in candidate.narrowed_registers
    }

    assert {name for name, _, _ in result.narrowed_register_values} == set(configured)
    assert all(
        value <= (1 << width) - 1
        for _, value, width in result.narrowed_register_values
    )
    assert result.product_register < 1 << configured.get(
        "mantissa_product", 30
    )


def test_extrema_tracker_records_exact_minimum_maximum_and_boundary_hits():
    candidate = candidate_by_id("C01_COEFFICIENT_WORDS")
    accumulator = _candidate_accumulator(candidate.candidate_id)
    values = tuple(
        (entry.name, value, entry.candidate_width)
        for entry, value in zip(
            candidate.narrowed_registers,
            (0, (1 << candidate.narrowed_registers[1].candidate_width) - 1,
             12),
        )
    )

    _update_extrema(accumulator, 1, values)

    extrema = accumulator["narrowed_stage_extrema"]
    assert extrema["coefficient_c1"]["observed_minimum"] == 0
    assert extrema["coefficient_c1"]["observed_maximum"] == 0
    assert extrema["coefficient_c2"]["observed_maximum"] == 65_535
    assert extrema["coefficient_c2"]["observed_value_equal_to_max"] is True
    assert extrema["coefficient_c2"]["input_with_value_equal_to_max"] == 1
    assert extrema["coefficient_c3"]["observed_minimum"] == 12


@pytest.mark.parametrize("width", [1, 15, 16, 29])
def test_unsigned_width_accepts_maximum_and_rejects_one_beyond(width):
    maximum = (1 << width) - 1
    assert store_unsigned(maximum, width, stage="boundary") == maximum
    with pytest.raises(ArithmeticFailure) as failure:
        store_unsigned(maximum + 1, width, stage="boundary")
    assert failure.value.kind == "overflow"
    assert failure.value.value == 1 << width
    assert failure.value.width == width


def test_product_accumulator_rejects_first_value_one_beyond_width():
    with pytest.raises(ArithmeticFailure) as failure:
        truncated_product(
            ((1, 0), (1, 0)),
            operand=8,
            output_fraction_bits=0,
            operand_fraction_bits=0,
            register_width=4,
            stage="product_boundary",
        )
    assert failure.value.kind == "overflow"
    assert failure.value.stage == "product_boundary.row[1]"
    assert failure.value.value == 16


def test_truncation_transition_uses_arithmetic_right_shift_without_rounding():
    rows = ((1, -1),)
    below = truncated_product(
        rows, 5, output_fraction_bits=0, operand_fraction_bits=0,
        register_width=3, stage="truncate",
    )
    at = truncated_product(
        rows, 6, output_fraction_bits=0, operand_fraction_bits=0,
        register_width=3, stage="truncate",
    )
    above = truncated_product(
        rows, 7, output_fraction_bits=0, operand_fraction_bits=0,
        register_width=3, stage="truncate",
    )
    assert (below, at, above) == (2, 3, 3)


def test_candidate_coefficient_and_product_width_extrema_match_definitions():
    candidate = candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")
    result = evaluate_reduced_width(3_012_415, candidate)
    observed = {name: (value, width) for name, value, width in result.narrowed_register_values}

    assert observed["coefficient_c1"][1] == 16
    assert observed["coefficient_c2"][1] == 16
    assert observed["coefficient_c3"][1] == 15
    assert observed["horner_r1"][1] == 16
    assert observed["horner_r2"][1] == 16
    assert observed["mantissa_product"][1] == 29
    assert observed["mantissa_product"][0] <= (1 << 29) - 1


def test_deterministic_comparison_excludes_only_timing_fields():
    document = {
        "metadata": {"wall_clock_elapsed_seconds": 4.1, "source_sha256": {"x": "y"}},
        "baseline": {"runtime_seconds": "3.2", "inputs_per_second": "10", "x": 1},
        "candidates": {
            "C01": {"runtime_seconds": "2.1", "inputs_per_second": "20", "candidate_pass": True}
        },
        "coverage": 3_133_452,
    }
    other = deepcopy(document)
    other["metadata"]["wall_clock_elapsed_seconds"] = 6.9
    other["baseline"]["runtime_seconds"] = "9.0"
    other["candidates"]["C01"]["inputs_per_second"] = "2"

    assert deterministic_content(document) == deterministic_content(other)
    other["coverage"] += 1
    assert deterministic_content(document) != deterministic_content(other)


def test_validator_requires_exhaustive_computational_testing_not_formal_proof():
    document = {
        "domain": {
            "minimum_inclusive": 1,
            "maximum_inclusive": 3_133_452,
            "valid_input_count": 3_133_452,
        },
        "validation_classification": "SAMPLED_EMPIRICAL_VALIDATION",
        "formal_mathematical_proof": False,
        "candidates": {},
    }

    with pytest.raises(ValueError, match="classification"):
        validate_result_document(document)
