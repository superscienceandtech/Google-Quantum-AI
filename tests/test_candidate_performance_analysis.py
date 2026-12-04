from __future__ import annotations

import json

import pytest

from invsqrt_opt.candidate_performance_analysis import (
    _normalization_boundaries,
    _decision,
    benchmark_bit_extraction_kernels,
    benchmark_input_set,
    build_input_sets,
    build_result,
    execution_order,
    profile_candidates,
    render_report,
    summarize,
    validate_result,
)


def _result_fixture():
    stats = {
        "count": 30,
        "mean": 0.1,
        "median": 0.1,
        "sample_standard_deviation": 0.01,
        "minimum": 0.08,
        "maximum": 0.12,
        "q1": 0.09,
        "q3": 0.11,
        "interquartile_range": 0.02,
    }
    per_input = {**stats, "median": 1e-5}
    benchmark = {
        "input_count": 512,
        "unique_input_count": 512,
        "candidate_order_per_repetition": [
            ["C03", "C04_OPS"],
            ["C04_OPS", "C03"],
        ]
        * 15,
        "warmups_per_candidate": 3,
        "repetitions_per_candidate": 30,
        "raw_seconds": {
            "C03": [0.1] * 30,
            "C04_OPS": [0.102] * 30,
        },
        "raw_seconds_per_input": {
            "C03": [0.1 / 512] * 30,
            "C04_OPS": [0.102 / 512] * 30,
        },
        "statistics_seconds": {"C03": stats, "C04_OPS": stats},
        "statistics_seconds_per_input": {
            "C03": per_input,
            "C04_OPS": per_input,
        },
        "paired_relative_difference_percent": {
            "observations": [2.0] * 30,
            "median": 2.0,
            "mean": 2.0,
            "bootstrap_median_95_percent_interval": [1.5, 2.5],
            "bootstrap_seed": 1,
            "bootstrap_resamples": 10_000,
        },
        "output_checksums_match": True,
    }
    profiles = {
        candidate: {
            "profiled_inputs": 1,
            "total_calls": 10,
            "primitive_calls": 10,
            "function_call_counts": {"reduced_width_arithmetic.py:1:_bit": 1},
            "top_cumulative_functions": [
                {
                    "function": "reduced_width_arithmetic.py:1:_bit",
                    "primitive_calls": 1,
                    "calls": 1,
                    "cumulative_seconds": 0.001,
                    "total_seconds": 0.001,
                }
            ],
            "profiling_overhead_included": True,
        }
        for candidate in ("C03", "C04_OPS")
    }
    memory = {
        candidate: {
            "sample_count": 1,
            "peak_bytes": stats,
            "current_bytes": stats,
            "method": "test fixture",
        }
        for candidate in ("C03", "C04_OPS")
    }
    return benchmark, profiles, memory


def test_input_sets_are_seeded_and_cover_boundary_classes() -> None:
    first = build_input_sets(seed=23, large_size=512)
    second = build_input_sets(seed=23, large_size=512)
    other_seed = build_input_sets(seed=24, large_size=512)

    assert first == second
    assert first["p002_historical_387"] == tuple(
        value for value in first["p002_historical_387"]
    )
    assert first["stratified_random_512"] != other_seed["stratified_random_512"]
    assert len(first["p002_historical_387"]) == 387
    assert len(first["stratified_random_512"]) == 512
    assert len(set(first["stratified_random_512"])) == 512
    assert first["stratified_random_512"][0] == 1
    assert first["stratified_random_512"][-1] == 3_133_452
    assert _normalization_boundaries().issubset(first["stratified_random_512"])


@pytest.mark.parametrize(
    ("seed", "large_size"),
    [(-1, 512), (True, 512), (23, 387), (23, 3_133_453)],
)
def test_input_set_rejects_invalid_configuration(seed: int, large_size: int) -> None:
    with pytest.raises(ValueError):
        build_input_sets(seed=seed, large_size=large_size)


def test_candidate_order_alternates_and_validates_repetition() -> None:
    assert execution_order(0) == ("C03", "C04_OPS")
    assert execution_order(1) == ("C04_OPS", "C03")
    assert execution_order(2) == ("C03", "C04_OPS")
    with pytest.raises(ValueError):
        execution_order(-1)
    with pytest.raises(ValueError):
        execution_order(True)


def test_statistics_include_dispersion_and_interquartile_range() -> None:
    result = summarize([1, 2, 3, 4, 5])

    assert result["count"] == 5
    assert result["mean"] == 3
    assert result["median"] == 3
    assert result["minimum"] == 1
    assert result["maximum"] == 5
    assert result["q1"] == 2
    assert result["q3"] == 4
    assert result["interquartile_range"] == 2
    assert result["sample_standard_deviation"] == pytest.approx(1.58113883)
    with pytest.raises(ValueError):
        summarize([])


def test_benchmark_configuration_fails_fast_without_running() -> None:
    with pytest.raises(ValueError, match="repetitions"):
        benchmark_input_set([1], repetitions=29)
    with pytest.raises(ValueError, match="warmups"):
        benchmark_input_set([1], warmups=0)
    with pytest.raises(ValueError, match="valid domain"):
        benchmark_input_set([0])


def test_bit_extraction_microbenchmark_confirms_equivalent_read_values() -> None:
    result = benchmark_bit_extraction_kernels(
        [1 << 21, (1 << 21) - 1],
        repetitions=30,
        warmups=1,
    )

    assert result["checksums_match"] is True
    assert result["reads_per_value"]["C03_repeated_helper_reads"] == 38
    assert result["reads_per_value"]["C04_tuple_cache_reads"] == 22
    assert len(result["raw_seconds"]["C03_repeated_helper_reads"]) == 30
    assert result["c04_cached_tuple_shallow_size_bytes"] > 0


def test_profiling_capture_is_labeled_as_instrumented() -> None:
    profiles = profile_candidates([1, 2])

    assert profiles["C03"]["profiled_inputs"] == 2
    assert profiles["C04_OPS"]["profiled_inputs"] == 2
    assert profiles["C03"]["profiling_overhead_included"] is True
    assert profiles["C04_OPS"]["profiling_overhead_included"] is True


def test_result_schema_decision_and_report_are_consistent() -> None:
    benchmarks = {
        "p002_historical_387": _result_fixture()[0],
        "stratified_random_512": _result_fixture()[0],
    }
    benchmark, profiles, memory = _result_fixture()
    result = build_result(
        input_sets={
            "p002_historical_387": tuple(range(1, 388)),
            "stratified_random_512": tuple(range(1, 513)),
        },
        benchmarks=benchmarks,
        extraction_microbenchmark={
            "normalized_value_count": 2,
            "reads_per_value": {
                "C03_repeated_helper_reads": 38,
                "C04_tuple_cache_reads": 22,
            },
            "warmups_per_kernel": 3,
            "repetitions_per_kernel": 30,
            "candidate_order_per_repetition": [],
            "raw_seconds": {
                "C03_repeated_helper_reads": [0.1] * 30,
                "C04_tuple_cache_reads": [0.09] * 30,
            },
            "statistics_seconds": {
                "C03_repeated_helper_reads": benchmark["statistics_seconds"]["C03"],
                "C04_tuple_cache_reads": benchmark["statistics_seconds"]["C04_OPS"],
            },
            "paired_relative_difference_percent": {
                "observations": [-10.0] * 30,
                "median": -10.0,
                "bootstrap_median_95_percent_interval": [-10.0, -10.0],
            },
            "checksums_match": True,
            "c04_cached_tuple_shallow_size_bytes": 216,
            "memory_note": "test fixture",
        },
        profiles=profiles,
        memory=memory,
        source_hashes={"source.py": "abc"},
        input_hashes={"artifact.json": "def"},
    )

    assert result["decision"]["status"] == "REJECT"
    validate_result(result)
    report = render_report(result)
    assert "Decision: REJECT" in report
    assert "profiler includes its own overhead" in report
    assert "quantum" in report
    assert render_report(result) == report
    assert _decision(benchmarks)["status"] == "REJECT"
    assert json.dumps(result, sort_keys=True) == json.dumps(result, sort_keys=True)
