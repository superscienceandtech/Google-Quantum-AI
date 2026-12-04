from __future__ import annotations

from collections import Counter
from decimal import Decimal

import pytest

from invsqrt_opt.candidate_performance_analysis import (
    build_input_sets,
    summarize,
)
from invsqrt_opt.contract import OFFICIAL_INVSQRT_SPEC
from invsqrt_opt.fastpath_candidate import (
    _candidate_evaluators,
    _stage_mismatches,
    balanced_candidate_orders,
    benchmark_input_set,
    build_result,
    evaluate_c05_fastpath,
    input_set_metadata,
    measure_memory,
    profile_candidates,
    render_report,
    validate_full_domain,
    validate_representative_inputs,
    validate_result,
)


def _representative_values() -> tuple[int, ...]:
    input_sets = build_input_sets(seed=90210, large_size=512)
    return tuple(
        sorted(
            set(input_sets["stratified_random_512"])
            | set(input_sets["p002_historical_387"])
        )
    )


def test_c05_matches_c03_and_c04_intermediates_on_representative_inputs() -> None:
    values = _representative_values()
    result = validate_representative_inputs(values)

    assert result["input_count"] == len(values)
    assert result["candidate_comparisons"] == 2 * len(values)
    assert result["stage_mismatch_count"] == 0
    assert result["failures"] == []
    assert result["pass"] is True


@pytest.mark.parametrize(
    "value",
    [1, 2, 3_133_451, 3_133_452, 1 << 20, (1 << 20) - 1],
)
def test_c05_is_deterministic_and_matches_each_exposed_stage(value: int) -> None:
    evaluators = _candidate_evaluators()
    c03 = evaluators["C03"](value)
    c04 = evaluators["C04_OPS"](value)
    first = evaluate_c05_fastpath(value)
    second = evaluate_c05_fastpath(value)

    assert _stage_mismatches(c03, first) == []
    assert _stage_mismatches(c04, first) == []
    assert first == second


@pytest.mark.parametrize("value", [0, 3_133_453, True, 1.0, "1"])
def test_c05_rejects_values_outside_the_integer_contract(value: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        evaluate_c05_fastpath(value)


def test_balanced_candidate_order_is_seeded_and_balanced() -> None:
    first = balanced_candidate_orders(repetitions=30, seed=47)
    second = balanced_candidate_orders(repetitions=30, seed=47)

    assert first == second
    assert len(first) == 30
    assert set(Counter(first).values()) == {5}
    assert all(set(order) == {"C03", "C04_OPS", "C05_FASTPATH"} for order in first)
    with pytest.raises(ValueError, match="repetitions"):
        balanced_candidate_orders(repetitions=29, seed=47)
    with pytest.raises(ValueError, match="seed"):
        balanced_candidate_orders(repetitions=30, seed=-1)


def test_input_set_digests_are_deterministic_and_unambiguous() -> None:
    input_sets = build_input_sets(seed=90210, large_size=512)
    first = input_set_metadata(input_sets)
    second = input_set_metadata(input_sets)

    assert first == second
    assert first["p002_historical_387"]["count"] == 387
    assert first["stratified_random_512"]["count"] == 512
    assert first["stratified_random_512"]["unique_count"] == 512
    assert all(len(metadata["sha256"]) == 64 for metadata in first.values())
    assert all(
        metadata["encoding"] == "concatenated unsigned 32-bit big-endian integers"
        for metadata in first.values()
    )


def test_benchmark_checks_results_and_reports_paired_statistics() -> None:
    result = benchmark_input_set(
        [1, 123_456, OFFICIAL_INVSQRT_SPEC.maximum_input],
        repetitions=30,
        warmups=3,
        seed=91,
    )

    assert result["input_count"] == 3
    assert result["repetitions_per_candidate"] == 30
    assert result["warmups_per_candidate"] == 3
    assert result["output_checksums_match"] is True
    assert result["stage_equivalence_prechecks"] == 6
    assert set(result["raw_seconds"]) == {"C03", "C04_OPS", "C05_FASTPATH"}
    for candidate in ("C03", "C04_OPS", "C05_FASTPATH"):
        assert len(result["raw_seconds"][candidate]) == 30
        assert result["statistics_seconds"][candidate]["count"] == 30
        assert result["statistics_seconds_per_input"][candidate]["count"] == 30
    for candidate in ("C04_OPS", "C05_FASTPATH"):
        comparison = result["paired_relative_latency_percent"][candidate]
        assert len(comparison["observations_percent"]) == 30
        assert len(comparison["bootstrap_median_95_percent_interval"]) == 2
    assert set(Counter(map(tuple, result["candidate_order_per_repetition"])).values()) == {
        5
    }


def test_statistics_profiling_and_memory_are_structured() -> None:
    stats = summarize([4, 1, 3, 2])
    profiles = profile_candidates([1, OFFICIAL_INVSQRT_SPEC.maximum_input])
    memory = {
        name: measure_memory(evaluator, [1])
        for name, evaluator in _candidate_evaluators().items()
    }

    assert stats["minimum"] == 1
    assert stats["maximum"] == 4
    for candidate in ("C03", "C04_OPS", "C05_FASTPATH"):
        assert profiles[candidate]["profiled_inputs"] == 2
        assert profiles[candidate]["total_calls"] > 0
        assert profiles[candidate]["profiler_overhead_included"] is True
        assert memory[candidate]["sample_count"] == 1
        assert memory[candidate]["peak_bytes"]["median"] > 0


def test_result_schema_decision_and_rendered_report_are_consistent() -> None:
    benchmark = benchmark_input_set([1, 200_000], repetitions=30, warmups=3, seed=13)
    for candidate, median, interval in (
        ("C04_OPS", 4.0, [3.0, 5.0]),
        ("C05_FASTPATH", -3.0, [-3.5, -2.5]),
    ):
        comparison = benchmark["paired_relative_latency_percent"][candidate]
        comparison["median_percent"] = median
        comparison["mean_percent"] = median
        comparison["bootstrap_median_95_percent_interval"] = interval

    benchmarks = {
        "p002_historical_387": benchmark,
        "stratified_random_4096": benchmark,
    }
    representative = {
        "input_count": 1_000,
        "candidate_comparisons": 2_000,
        "stage_mismatch_count": 0,
        "failures": [],
        "pass": True,
    }
    full = {
        "classification": "EXHAUSTIVE_COMPUTATIONAL_TESTING",
        "minimum_inclusive": 1,
        "maximum_inclusive": 3_133_452,
        "inputs_evaluated": 3_133_452,
        "expected_input_count": 3_133_452,
        "arithmetic_failure_count": 0,
        "intermediate_stage_mismatch_count": 0,
        "output_mismatch_count": 0,
        "repeated_execution_mismatch_count": 0,
        "precision_violation_count": 0,
        "maximum_absolute_phase_error_turns": "0",
        "maximum_absolute_error_input": 1,
        "maximum_relative_phase_error": "0",
        "maximum_relative_error_input": 1,
        "precision_limit": "0",
        "precision_margin": "0",
        "rms_absolute_phase_error_turns": "0",
        "rms_relative_phase_error": "0",
        "failure_examples": [],
        "pass": True,
    }
    evaluators = _candidate_evaluators()
    profiles = profile_candidates([1])
    memory = {
        name: measure_memory(evaluator, [1])
        for name, evaluator in evaluators.items()
    }
    result = build_result(
        input_sets={
            "p002_historical_387": tuple(range(1, 388)),
            "stratified_random_4096": tuple(range(1, 4_097)),
        },
        representative_validation=representative,
        full_validation=full,
        benchmarks=benchmarks,
        profiles=profiles,
        memory=memory,
        source_hashes={"source.py": "a" * 64},
        input_hashes={"input.json": "b" * 64},
    )

    validate_result(result)
    report = render_report(result)
    assert result["decision"]["status"] == "RETAIN C05_FASTPATH"
    assert set(result["input_set_metadata"]) == set(benchmarks)
    assert "Decision: RETAIN C05_FASTPATH" in report
    assert "C05_FASTPATH vs C03" in report
    assert "Input set SHA-256 digests" in report
    assert "Source and input artifact SHA-256" in report
    assert "No quantum gate" in report
    assert render_report(result) == report


def test_retention_requires_full_domain_validation() -> None:
    with pytest.raises(ValueError, match="full-domain"):
        validate_result(
            {
                "schema_version": "1",
                "candidate": {"id": "C05_FASTPATH"},
                "contract": {
                    "relative_precision_limit": str(
                        Decimal(1)
                        / (1 << OFFICIAL_INVSQRT_SPEC.precision_bits)
                    ),
                    "full_domain_validation": {"inputs_evaluated": 0},
                },
                "input_set_metadata": {
                    "fixture": {
                        "count": 1,
                        "unique_count": 1,
                        "sha256": "a" * 64,
                    }
                },
                "decision": {"status": "RETAIN C05_FASTPATH"},
            }
        )


def test_full_domain_validation_configuration_covers_official_bounds() -> None:
    assert OFFICIAL_INVSQRT_SPEC.minimum_input == 1
    assert OFFICIAL_INVSQRT_SPEC.maximum_input == 3_133_452
    assert callable(validate_full_domain)
