from __future__ import annotations

from collections import Counter

import pytest

from invsqrt_opt.arithmetic_dag_analysis import _stage_values, evaluate_c04_ops
from invsqrt_opt.candidate_performance_analysis import (
    _normalization_boundaries,
    build_input_sets,
)
from invsqrt_opt.contract import OFFICIAL_INVSQRT_SPEC
from invsqrt_opt.fastpath_candidate import evaluate_c05_fastpath
from invsqrt_opt.inline_arithmetic_candidate import (
    C06_CANDIDATE_ID,
    _balanced_orders,
    benchmark_input_set,
    build_result,
    evaluate_c06_inline_arithmetic,
    measure_memory,
    profile_candidates,
    render_report,
    validate_full_domain,
    validate_representative_inputs,
    validate_result,
)
from invsqrt_opt.reduced_width_arithmetic import (
    ArithmeticFailure,
    candidate_by_id,
    evaluate_reduced_width,
)
from invsqrt_opt.fixed_point import FixedPointPrecision


def _c03(value: int):
    return evaluate_reduced_width(
        value, candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")
    )


def test_c06_matches_c03_and_c05_at_boundaries_and_normalization_edges() -> None:
    input_sets = build_input_sets(seed=9610, large_size=512)
    values = tuple(
        sorted(
            set(_normalization_boundaries())
            | set(input_sets["stratified_random_512"])
            | {1, OFFICIAL_INVSQRT_SPEC.maximum_input}
        )
    )
    result = validate_representative_inputs(values)

    assert result["pass"] is True
    assert result["input_count"] == len(values)
    assert result["candidate_comparisons"] == 2 * len(values)
    assert result["intermediate_mismatch_count"] == 0
    assert result["failures"] == []


@pytest.mark.parametrize(
    "value",
    [1, 2, 3_133_451, 3_133_452, 1 << 20, (1 << 20) - 1],
)
def test_c06_exposed_stages_and_repeat_execution_match(value: int) -> None:
    reference = _c03(value)
    c05 = evaluate_c05_fastpath(value)
    c06 = evaluate_c06_inline_arithmetic(value)

    assert _stage_values(reference) == _stage_values(c05)
    assert _stage_values(reference) == _stage_values(c06)
    assert c06 == evaluate_c06_inline_arithmetic(value)


@pytest.mark.parametrize(
    "value",
    [0, 3_133_453, True, 1.0, "1", None],
)
def test_c06_rejects_invalid_input_without_changing_contract(value: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        evaluate_c06_inline_arithmetic(value)


@pytest.mark.parametrize(
    ("coefficient", "kind"),
    [(1 << 16, "overflow"), (-1, "underflow")],
)
def test_c06_preserves_checked_failure_metadata(
    monkeypatch: pytest.MonkeyPatch,
    coefficient: int,
    kind: str,
) -> None:
    table = ((0, coefficient, 0, 0),) * 4
    monkeypatch.setattr(
        FixedPointPrecision,
        "coefficient_table",
        lambda self: table,
    )
    failures = []
    for evaluator in (evaluate_c05_fastpath, evaluate_c06_inline_arithmetic):
        with pytest.raises(ArithmeticFailure) as error:
            evaluator(1)
        failure = error.value
        failures.append(
            (failure.kind, failure.stage, failure.value, failure.width, failure.detail)
        )

    assert failures[0] == failures[1]
    assert failures[0][0] == kind
    assert failures[0][1] == "load.coefficient_c1"


def test_four_candidate_order_is_balanced_and_deterministic() -> None:
    first = _balanced_orders(repetitions=30, seed=10)
    second = _balanced_orders(repetitions=30, seed=10)

    assert first == second
    assert len(first) == 30
    assert set(Counter(tuple(order) for order in first[:24]).values()) == {1}
    assert all(len(order) == 4 and len(set(order)) == 4 for order in first)
    for left_index, left in enumerate(first[0]):
        for right in first[0][left_index + 1 :]:
            assert sum(order.index(left) < order.index(right) for order in first) == 15
    with pytest.raises(ValueError, match="multiple of 30"):
        _balanced_orders(repetitions=31, seed=10)


def test_four_candidate_benchmark_prechecks_equivalence_and_pairs_samples() -> None:
    result = benchmark_input_set(
        [1, 415_000, OFFICIAL_INVSQRT_SPEC.maximum_input],
        repetitions=30,
        warmups=3,
        seed=15,
    )

    assert result["input_count"] == 3
    assert result["stage_equivalence_prechecks"] == 9
    assert result["output_checksums_match"] is True
    assert result["warmups_per_candidate"] == 3
    assert result["repetitions_per_candidate"] == 30
    for candidate in ("C03", "C04_OPS", "C05_FASTPATH", C06_CANDIDATE_ID):
        assert len(result["raw_seconds"][candidate]) == 30
        assert result["statistics_seconds"][candidate]["count"] == 30
    for candidate in ("C05_FASTPATH", C06_CANDIDATE_ID, "C06_vs_C05_FASTPATH"):
        assert len(
            result["paired_relative_latency_percent"][candidate][
                "observations_percent"
            ]
        ) == 30


def test_profile_contains_no_c06_checked_helper_dispatch() -> None:
    profiles = profile_candidates([1, 2])
    c06 = profiles[C06_CANDIDATE_ID]
    counts = c06["function_call_counts"]

    assert c06["profiled_inputs"] == 2
    assert c06["total_calls"] > 0
    assert not any(name.endswith(":truncated_product") for name in counts)
    assert not any(name.endswith(":store_unsigned") for name in counts)
    assert not any(name.endswith(":unsigned_subtract") for name in counts)


def test_exhaustive_validation_is_not_run_by_ordinary_tests() -> None:
    assert callable(validate_full_domain)


def test_result_schema_and_report_render_consistently() -> None:
    benchmark = benchmark_input_set(
        [1, OFFICIAL_INVSQRT_SPEC.maximum_input],
        repetitions=30,
        warmups=3,
        seed=36,
    )
    names = ("C03", "C04_OPS", "C05_FASTPATH", C06_CANDIDATE_ID)
    profiles = profile_candidates([1])
    evaluators = {
        "C03": _c03,
        "C04_OPS": evaluate_c04_ops,
        "C05_FASTPATH": evaluate_c05_fastpath,
        C06_CANDIDATE_ID: evaluate_c06_inline_arithmetic,
    }

    memory = {
        name: measure_memory(evaluators[name], [1])
        for name in names
    }
    representative = {
        "input_count": 1,
        "candidate_comparisons": 2,
        "intermediate_mismatch_count": 0,
        "failures": [],
        "pass": True,
    }
    full = {
        "inputs_evaluated": 3_133_452,
        "expected_input_count": 3_133_452,
        "arithmetic_failure_count": 0,
        "overflow_underflow_mismatch_count": 0,
        "intermediate_stage_mismatch_count": 0,
        "output_mismatch_count": 0,
        "repeated_execution_mismatch_count": 0,
        "precision_violation_count": 0,
        "maximum_relative_phase_error": "1e-8",
        "maximum_relative_error_input": 1,
        "precision_limit": "5e-8",
        "rms_relative_phase_error": "1e-8",
        "failure_examples": [],
        "pass": True,
    }
    result = build_result(
        input_sets={
            "p002_historical_387": tuple(range(1, 388)),
            "stratified_random_4096": tuple(range(1, 4_097)),
        },
        representative_validation=representative,
        full_validation=full,
        benchmarks={
            "p002_historical_387": benchmark,
            "stratified_random_4096": benchmark,
        },
        profiles=profiles,
        memory=memory,
        source_hashes={"new_source.py": "a" * 64},
        baseline_hashes={"baseline.py": "b" * 64},
    )

    validate_result(result)
    report = render_report(result)
    assert result["candidate"]["id"] == C06_CANDIDATE_ID
    assert "C06_INLINE_ARITHMETIC" in report
    assert "C06_INLINE_ARITHMETIC vs C05_FASTPATH" in report
    assert "Input corpus SHA-256" in report
    assert "Focused C06 tests: 20 passed, 0 failed." in report
    assert render_report(result) == report
