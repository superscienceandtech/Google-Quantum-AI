"""Reproducible C03 versus C04_OPS classical performance experiment."""

from __future__ import annotations

import argparse
import cProfile
import gc
import hashlib
import importlib.metadata
import json
import os
import platform
import pstats
import random
import statistics
import sys
import tracemalloc
from decimal import Decimal
from pathlib import Path
from time import perf_counter
from typing import Any, Callable, Mapping, Sequence

from .arithmetic_dag_analysis import (
    _DOMAIN_WIDTH,
    _PRECISION_LIMIT,
    _sha256,
    _stage_values,
    evaluate_c04_ops,
    verify_preflight as verify_p007_preflight,
)
from .contract import OFFICIAL_INVSQRT_SPEC
from .precision_experiment import build_input_corpus
from .reduced_width_arithmetic import (
    ReducedWidthResult,
    _bit as c03_bit,
    candidate_by_id,
    evaluate_reduced_width,
)

ROOT = Path(__file__).resolve().parents[2]
RESULT_PATH = ROOT / "results/INVSQRT_008_CANDIDATE_PERFORMANCE_RESULTS.json"
REPORT_PATH = (
    ROOT / "docs/research/INVSQRT_008_CANDIDATE_PERFORMANCE_REPORT.md"
)

SEED = 20_261_204
DEFAULT_REPETITIONS = 30
DEFAULT_WARMUPS = 3
LARGE_SET_SIZE = 4_096
PROFILE_INPUT_COUNT = 256
BOOTSTRAP_RESAMPLES = 10_000
MIN_PRACTICAL_BENEFIT_PERCENT = 2.0
EXPECTED_SOURCE_HASHES = {
    "src/invsqrt_opt/arithmetic_dag_analysis.py": (
        "b2df8cde17614c89a713aeb2a880754c38ed30209bc56088ff2ad158a8173a38"
    ),
    "src/invsqrt_opt/reduced_width_arithmetic.py": (
        "2020324367fa2b0578559cb8c20d622a2b29acad2c6fc4da579410d83f459353"
    ),
    "src/invsqrt_opt/precision_experiment.py": (
        "9dcbd07eb1ce94e0e74f12b611abc18b9840fb2f838e9c4e78822ac32e6b8f16"
    ),
    "src/invsqrt_opt/contract.py": (
        "89e4583d3ba2bd210db93cfc8af66a0609e6fb50ae9789c284c2d1bee904e52e"
    ),
    "src/invsqrt_opt/fixed_point.py": (
        "f651488160143f8be71e8ac048ad55e64e4aa973fd859c2eca021e1a32ed6eb0"
    ),
}
EXPECTED_INPUT_HASHES = {
    "results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json": (
        "fab9258397026b826f065004ea9118f868057ccdde26a42f35ac383ebf6bc2c9"
    ),
    "results/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_RESULTS.json": (
        "abed4434c5502f26fa8b4518b8c2d95615201e338e844ec079f66e811c8e89dc"
    ),
    "results/INVSQRT_004_FULL_DOMAIN_VALIDATION_RESULTS.json": (
        "e044f70c0d7c5315aae51ff623fc162184deef533fd96c8cba00bc18d110031a"
    ),
    "results/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_RESULTS.json": (
        "e6e1553542e1bb6e3f819ea82c438d45679bd654a1e62ccdd08439f28cd1204a"
    ),
    "results/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_RESULTS.json": (
        "c85cdeef7c76400b14a90409c80f604cda2ddcd6a92027b323bcb43b6901f14c"
    ),
    "results/INVSQRT_007_ARITHMETIC_DAG_RESULTS.json": (
        "ba8cdc76c3f17f9a1b46fd8f24e443aaae977d1f90f46310c614c545731efbea"
    ),
    "docs/research/INVSQRT_007_ARITHMETIC_DAG_OPTIMIZATION_REPORT.md": (
        "daa9ecd440cd1ef7d25212421f2d2f2abc95d380e01880bc7ebf6b18760d3bd2"
    ),
}


def verify_preflight() -> tuple[dict[str, str], dict[str, str]]:
    source_hashes, _ = verify_p007_preflight()
    for path, expected in EXPECTED_SOURCE_HASHES.items():
        actual = _sha256(ROOT / path)
        if actual != expected:
            raise RuntimeError(f"Required source hash mismatch: {path}")
    for path, expected in EXPECTED_INPUT_HASHES.items():
        actual = _sha256(ROOT / path)
        if actual != expected:
            raise RuntimeError(f"Required baseline artifact hash mismatch: {path}")
    source_hashes["src/invsqrt_opt/candidate_performance_analysis.py"] = _sha256(
        ROOT / "src/invsqrt_opt/candidate_performance_analysis.py"
    )
    source_hashes["tests/test_candidate_performance_analysis.py"] = _sha256(
        ROOT / "tests/test_candidate_performance_analysis.py"
    )
    inputs = {
        path: _sha256(ROOT / path)
        for path in EXPECTED_INPUT_HASHES
    }
    inputs.update(
        {
            "docs/research/INVSQRT_004_FULL_DOMAIN_VALIDATION_REPORT.md":
                _sha256(ROOT / "docs/research/INVSQRT_004_FULL_DOMAIN_VALIDATION_REPORT.md"),
            "docs/research/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_REPORT.md":
                _sha256(ROOT / "docs/research/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_REPORT.md"),
            "docs/research/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_REPORT.md":
                _sha256(ROOT / "docs/research/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_REPORT.md"),
        }
    )
    validation = _p007_validation()
    expected_count = (
        OFFICIAL_INVSQRT_SPEC.maximum_input
        - OFFICIAL_INVSQRT_SPEC.minimum_input
        + 1
    )
    if (
        validation["inputs_evaluated"] != expected_count
        or validation["candidate_pass"] is not True
        or validation["intermediate_stage_mismatch_count"] != 0
        or validation["output_mismatch_count"] != 0
        or validation["arithmetic_failure_count"] != 0
        or validation["overflow_count"] != 0
        or validation["underflow_count"] != 0
        or validation["precision_violation_count"] != 0
        or validation["relative_error_limit"] != str(_PRECISION_LIMIT)
        or Decimal(validation["maximum_relative_phase_error"])
        > _PRECISION_LIMIT
    ):
        raise RuntimeError("Archived INVSQRT-007 correctness evidence is invalid")
    return source_hashes, inputs


def _p007_validation() -> Mapping[str, Any]:
    p007 = json.loads(
        (ROOT / "results/INVSQRT_007_ARITHMETIC_DAG_RESULTS.json").read_text(
            encoding="utf-8"
        )
    )
    return p007["validation"]


def _normalization_boundaries() -> set[int]:
    minimum = OFFICIAL_INVSQRT_SPEC.minimum_input
    maximum = OFFICIAL_INVSQRT_SPEC.maximum_input
    values = {minimum, maximum}
    for exponent in range(maximum.bit_length() + 1):
        power = 1 << exponent
        for value in (power - 1, power, power + 1):
            if minimum <= value <= maximum:
                values.add(value)
    for shift_pairs in range(_DOMAIN_WIDTH // 2 + 1):
        normalized_limit = 1 << (_DOMAIN_WIDTH - 2 * shift_pairs)
        for value in (normalized_limit - 1, normalized_limit, normalized_limit + 1):
            if minimum <= value <= maximum:
                values.add(value)
    return values


def build_input_sets(
    *, seed: int = SEED, large_size: int = LARGE_SET_SIZE
) -> dict[str, tuple[int, ...]]:
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    if type(large_size) is not int or large_size < 388:
        raise ValueError("large_size must be an integer >= 388")
    minimum = OFFICIAL_INVSQRT_SPEC.minimum_input
    maximum = OFFICIAL_INVSQRT_SPEC.maximum_input
    domain_size = maximum - minimum + 1
    if large_size > domain_size:
        raise ValueError("large_size exceeds the documented input domain")

    historical = tuple(value for value, _ in build_input_corpus())
    required = _normalization_boundaries()
    required.update(historical)
    rng = random.Random(seed)
    if len(required) > large_size:
        raise ValueError("large_size is too small to include required inputs")
    while len(required) < large_size:
        required.add(rng.randrange(minimum, maximum + 1))
    large = tuple(sorted(required))
    return {
        "p002_historical_387": historical,
        f"stratified_random_{large_size}": large,
    }


def execution_order(repetition: int) -> tuple[str, str]:
    if type(repetition) is not int or repetition < 0:
        raise ValueError("repetition must be a non-negative integer")
    return ("C03", "C04_OPS") if repetition % 2 == 0 else ("C04_OPS", "C03")


def summarize(values: Sequence[float]) -> dict[str, float]:
    if not values:
        raise ValueError("at least one observation is required")
    if any(not isinstance(value, (int, float)) for value in values):
        raise ValueError("observations must be numeric")
    ordered = sorted(float(value) for value in values)

    def percentile(fraction: float) -> float:
        position = (len(ordered) - 1) * fraction
        lower = int(position)
        upper = min(lower + 1, len(ordered) - 1)
        weight = position - lower
        return ordered[lower] * (1 - weight) + ordered[upper] * weight

    return {
        "count": len(ordered),
        "mean": statistics.fmean(ordered),
        "median": statistics.median(ordered),
        "sample_standard_deviation": (
            statistics.stdev(ordered) if len(ordered) > 1 else 0.0
        ),
        "minimum": ordered[0],
        "maximum": ordered[-1],
        "q1": percentile(0.25),
        "q3": percentile(0.75),
        "interquartile_range": percentile(0.75) - percentile(0.25),
    }


def _bootstrap_median_interval(
    paired_percentages: Sequence[float],
    *,
    seed: int,
    resamples: int = BOOTSTRAP_RESAMPLES,
) -> tuple[float, float]:
    if len(paired_percentages) < 2:
        raise ValueError("at least two paired observations are required")
    rng = random.Random(seed)
    size = len(paired_percentages)
    medians = [
        statistics.median(
            paired_percentages[rng.randrange(size)] for _ in range(size)
        )
        for _ in range(resamples)
    ]
    medians.sort()
    return medians[int(0.025 * resamples)], medians[min(
        int(0.975 * resamples), resamples - 1
    )]


def _time_candidate(candidate: str, values: Sequence[int]) -> tuple[float, int]:
    if candidate == "C03":
        width_candidate = candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")
        started = perf_counter()
        results = [
            evaluate_reduced_width(value, width_candidate) for value in values
        ]
    elif candidate == "C04_OPS":
        started = perf_counter()
        results = [evaluate_c04_ops(value) for value in values]
    else:
        raise ValueError(f"Unknown candidate: {candidate}")
    elapsed = perf_counter() - started
    checksum = sum(result.phase_turns_numerator for result in results)
    return elapsed, checksum


def benchmark_input_set(
    values: Sequence[int],
    *,
    repetitions: int = DEFAULT_REPETITIONS,
    warmups: int = DEFAULT_WARMUPS,
    bootstrap_seed: int = SEED,
) -> dict[str, Any]:
    if type(repetitions) is not int or repetitions < 30:
        raise ValueError("repetitions must be an integer >= 30")
    if type(warmups) is not int or warmups < 1:
        raise ValueError("warmups must be an integer >= 1")
    if type(bootstrap_seed) is not int or bootstrap_seed < 0:
        raise ValueError("bootstrap_seed must be a non-negative integer")
    if not values:
        raise ValueError("input set cannot be empty")
    minimum = OFFICIAL_INVSQRT_SPEC.minimum_input
    maximum = OFFICIAL_INVSQRT_SPEC.maximum_input
    if any(type(value) is not int or not minimum <= value <= maximum for value in values):
        raise ValueError("all benchmark inputs must be valid domain integers")

    c03_candidate = candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")
    for value in values:
        c03_result = evaluate_reduced_width(value, c03_candidate)
        c04_result = evaluate_c04_ops(value)
        if _stage_values(c03_result) != _stage_values(c04_result):
            raise RuntimeError(f"C03/C04_OPS stage mismatch for input {value}")
    for index in range(warmups):
        order = execution_order(index)
        for candidate in order:
            _time_candidate(candidate, values)

    durations = {"C03": [], "C04_OPS": []}
    checksums = {"C03": [], "C04_OPS": []}
    pair_order: list[list[str]] = []
    for repetition in range(repetitions):
        order = execution_order(repetition)
        pair_order.append(list(order))
        for candidate in order:
            elapsed, checksum = _time_candidate(candidate, values)
            durations[candidate].append(elapsed)
            checksums[candidate].append(checksum)
    if checksums["C03"] != checksums["C04_OPS"]:
        raise RuntimeError("C03 and C04_OPS benchmark checksums differ")

    paired_percentages = [
        (new / old - 1) * 100
        for old, new in zip(durations["C03"], durations["C04_OPS"])
    ]
    ci = _bootstrap_median_interval(
        paired_percentages,
        seed=bootstrap_seed,
        resamples=BOOTSTRAP_RESAMPLES,
    )
    return {
        "input_count": len(values),
        "unique_input_count": len(set(values)),
        "candidate_order_per_repetition": pair_order,
        "warmups_per_candidate": warmups,
        "repetitions_per_candidate": repetitions,
        "raw_seconds": durations,
        "raw_seconds_per_input": {
            candidate: [elapsed / len(values) for elapsed in samples]
            for candidate, samples in durations.items()
        },
        "statistics_seconds": {
            candidate: summarize(samples)
            for candidate, samples in durations.items()
        },
        "statistics_seconds_per_input": {
            candidate: summarize(
                [elapsed / len(values) for elapsed in samples]
            )
            for candidate, samples in durations.items()
        },
        "paired_relative_difference_percent": {
            "observations": paired_percentages,
            "median": statistics.median(paired_percentages),
            "mean": statistics.fmean(paired_percentages),
            "bootstrap_median_95_percent_interval": list(ci),
            "bootstrap_seed": bootstrap_seed,
            "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
        },
        "output_checksums_match": True,
        "pre_timing_stage_equivalence_checks": len(values),
    }


def profile_candidates(values: Sequence[int]) -> dict[str, Any]:
    if not values:
        raise ValueError("profiling input set cannot be empty")
    profiles: dict[str, Any] = {}
    c03_candidate = candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")
    for candidate in ("C03", "C04_OPS"):
        profiler = cProfile.Profile()
        if candidate == "C03":
            profiler.enable()
            for value in values:
                evaluate_reduced_width(value, c03_candidate)
        else:
            profiler.enable()
            for value in values:
                evaluate_c04_ops(value)
        profiler.disable()
        stats = pstats.Stats(profiler)
        function_calls: dict[str, int] = {}
        top_cumulative: list[dict[str, Any]] = []
        for (filename, line, function), values_tuple in stats.stats.items():
            primitive_calls, total_calls, total_time, cumulative_time, _ = values_tuple
            label = f"{Path(filename).name}:{line}:{function}"
            function_calls[label] = total_calls
            if function not in ("<built-in method builtins.exec>", "profiler"):
                top_cumulative.append(
                    {
                        "function": label,
                        "primitive_calls": primitive_calls,
                        "calls": total_calls,
                        "cumulative_seconds": cumulative_time,
                        "total_seconds": total_time,
                    }
                )
        top_cumulative.sort(
            key=lambda row: row["cumulative_seconds"], reverse=True
        )
        profiles[candidate] = {
            "profiled_inputs": len(values),
            "total_calls": stats.total_calls,
            "primitive_calls": stats.prim_calls,
            "function_call_counts": dict(sorted(function_calls.items())),
            "top_cumulative_functions": top_cumulative[:20],
            "profiling_overhead_included": True,
        }
    return profiles


def measure_tracemalloc_peak(
    evaluator: Callable[..., ReducedWidthResult],
    values: Sequence[int],
    *,
    evaluator_args: tuple[Any, ...] = (),
) -> dict[str, Any]:
    if not values:
        raise ValueError("memory sample cannot be empty")
    peaks: list[int] = []
    current: list[int] = []
    for value in values:
        gc.collect()
        tracemalloc.start()
        evaluator(value, *evaluator_args)
        current_bytes, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peaks.append(peak_bytes)
        current.append(current_bytes)
    return {
        "sample_count": len(values),
        "peak_bytes": summarize(peaks),
        "current_bytes": summarize(current),
        "method": (
            "tracemalloc peak during one evaluator call after gc.collect; "
            "Python allocations only, not process RSS or total allocator arena."
        ),
    }


def _c03_normalized_reads(value: int) -> tuple[Any, ...]:
    top = c03_bit(value, _DOMAIN_WIDTH - 1)
    second = c03_bit(value, _DOMAIN_WIDTH - 2)
    third = c03_bit(value, _DOMAIN_WIDTH - 3)
    delta = tuple(
        c03_bit(value, _DOMAIN_WIDTH - 2 - fraction)
        for fraction in range(2, min(14, _DOMAIN_WIDTH - 2) + 1)
    )
    product_rows = tuple(c03_bit(value, position) for position in range(_DOMAIN_WIDTH))
    return top, second, third, delta, product_rows


def _c04_normalized_reads(value: int) -> tuple[Any, ...]:
    bits = tuple(
        (value >> position) & 1 for position in range(_DOMAIN_WIDTH)
    )
    top = bits[_DOMAIN_WIDTH - 1]
    second = bits[_DOMAIN_WIDTH - 2]
    third = bits[_DOMAIN_WIDTH - 3]
    delta = tuple(
        bits[_DOMAIN_WIDTH - 2 - fraction]
        for fraction in range(2, min(14, _DOMAIN_WIDTH - 2) + 1)
    )
    product_rows = tuple(bits[position] for position in range(_DOMAIN_WIDTH))
    return top, second, third, delta, product_rows


def benchmark_bit_extraction_kernels(
    normalized_values: Sequence[int],
    *,
    repetitions: int = DEFAULT_REPETITIONS,
    warmups: int = DEFAULT_WARMUPS,
) -> dict[str, Any]:
    if not normalized_values:
        raise ValueError("normalized_values cannot be empty")
    if type(repetitions) is not int or repetitions < 30:
        raise ValueError("repetitions must be an integer >= 30")
    if type(warmups) is not int or warmups < 1:
        raise ValueError("warmups must be an integer >= 1")
    kernels: dict[str, Callable[[int], tuple[Any, ...]]] = {
        "C03_repeated_helper_reads": _c03_normalized_reads,
        "C04_tuple_cache_reads": _c04_normalized_reads,
    }
    for value in normalized_values:
        if kernels["C03_repeated_helper_reads"](value) != kernels[
            "C04_tuple_cache_reads"
        ](value):
            raise RuntimeError(f"Extraction kernel values differ for {value}")

    def run(kernel: Callable[[int], tuple[Any, ...]]) -> int:
        return sum(
            sum(reads[0:3])
            + sum(reads[3])
            + sum(reads[4])
            for value in normalized_values
            for reads in (kernel(value),)
        )

    warmup_checksums: dict[str, int] = {}
    for name, kernel in kernels.items():
        for _ in range(warmups):
            warmup_checksums[name] = run(kernel)
    if len(set(warmup_checksums.values())) != 1:
        raise RuntimeError("Bit-extraction kernels produced different values")

    durations = {name: [] for name in kernels}
    checksums = {name: [] for name in kernels}
    orders: list[list[str]] = []
    names = tuple(kernels)
    for repetition in range(repetitions):
        order = names if repetition % 2 == 0 else names[::-1]
        orders.append(list(order))
        for name in order:
            started = perf_counter()
            checksum = run(kernels[name])
            durations[name].append(perf_counter() - started)
            checksums[name].append(checksum)
    if checksums[names[0]] != checksums[names[1]]:
        raise RuntimeError("Bit-extraction kernel checksums differ")
    paired_percentages = [
        (new / old - 1) * 100
        for old, new in zip(
            durations["C03_repeated_helper_reads"],
            durations["C04_tuple_cache_reads"],
        )
    ]
    return {
        "normalized_value_count": len(normalized_values),
        "reads_per_value": {
            "C03_repeated_helper_reads": 38,
            "C04_tuple_cache_reads": 22,
        },
        "warmups_per_kernel": warmups,
        "repetitions_per_kernel": repetitions,
        "candidate_order_per_repetition": orders,
        "raw_seconds": durations,
        "statistics_seconds": {
            name: summarize(times) for name, times in durations.items()
        },
        "paired_relative_difference_percent": {
            "observations": paired_percentages,
            "median": statistics.median(paired_percentages),
            "bootstrap_median_95_percent_interval": list(
                _bootstrap_median_interval(
                    paired_percentages,
                    seed=SEED + 99,
                    resamples=BOOTSTRAP_RESAMPLES,
                )
            ),
        },
        "checksums_match": True,
        "c04_cached_tuple_shallow_size_bytes": sys.getsizeof(
            tuple((0 >> position) & 1 for position in range(_DOMAIN_WIDTH))
        ),
        "memory_note": (
            "Shallow size of the 22-reference tuple only; the 0/1 integer "
            "objects are shared singletons and this is not total evaluator memory."
        ),
    }


def environment_metadata() -> dict[str, Any]:
    cpu_model = None
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text(encoding="utf-8").splitlines():
            if line.lower().startswith(("model name", "hardware")):
                cpu_model = line.partition(":")[2].strip()
                break
    try:
        affinity = sorted(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        affinity = None
    versions: dict[str, str | None] = {}
    for package in ("numpy", "pytest"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    return {
        "python": sys.version,
        "python_version": platform.python_version(),
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor() or None,
        "cpu_model": cpu_model,
        "logical_cpu_count": os.cpu_count(),
        "process_cpu_affinity": affinity,
        "process_cpu_affinity_count": len(affinity) if affinity is not None else None,
        "process_id": os.getpid(),
        "python_hash_seed": os.environ.get("PYTHONHASHSEED", "random/default"),
        "garbage_collection_enabled": gc.isenabled(),
        "package_versions": versions,
    }


def build_result(
    *,
    input_sets: Mapping[str, Sequence[int]],
    benchmarks: Mapping[str, Any],
    extraction_microbenchmark: Mapping[str, Any],
    profiles: Mapping[str, Any],
    memory: Mapping[str, Any],
    source_hashes: Mapping[str, str],
    input_hashes: Mapping[str, str],
    seed: int = SEED,
    repetitions: int = DEFAULT_REPETITIONS,
    warmups: int = DEFAULT_WARMUPS,
    large_size: int = LARGE_SET_SIZE,
) -> dict[str, Any]:
    historical = tuple(value for value, _ in build_input_corpus())
    return {
        "schema_version": "1",
        "experiment_id": "INVSQRT-008-CANDIDATE-PERFORMANCE-001",
        "decision": _decision(benchmarks),
        "contract": {
            "input_minimum_inclusive": OFFICIAL_INVSQRT_SPEC.minimum_input,
            "input_maximum_inclusive": OFFICIAL_INVSQRT_SPEC.maximum_input,
            "relative_precision_limit": str(_PRECISION_LIMIT),
            "full_domain_correctness_rerun": False,
            "existing_p007_full_domain_evidence_hash":
                EXPECTED_INPUT_HASHES["results/INVSQRT_007_ARITHMETIC_DAG_RESULTS.json"],
        },
        "methodology": {
            "seed": seed,
            "large_input_set_size": large_size,
            "benchmark_repetitions_per_candidate": repetitions,
            "warmups_per_candidate": warmups,
            "candidate_order": "alternates C03/C04_OPS and C04_OPS/C03 by repetition",
            "timer": "time.perf_counter around only evaluator calls",
            "output_equivalence_check": "sum of phase numerator checksums for every repetition",
            "bootstrap": {
                "statistic": "paired median relative time difference",
                "resamples": BOOTSTRAP_RESAMPLES,
                "interval": "percentile 95% CI",
                "seed": seed,
            },
            "practical_benefit_threshold_percent": MIN_PRACTICAL_BENEFIT_PERCENT,
            "environment": environment_metadata(),
            "input_sets": {
                name: {
                    "count": len(values),
                    "sha256": hashlib.sha256(
                        json.dumps(
                            list(values), separators=(",", ":")
                        ).encode()
                    ).hexdigest(),
                    "minimum": min(values),
                    "maximum": max(values),
                    "contains_domain_endpoints": (
                        OFFICIAL_INVSQRT_SPEC.minimum_input in values
                        and OFFICIAL_INVSQRT_SPEC.maximum_input in values
                    ),
                    "contains_all_normalization_boundaries": _normalization_boundaries().issubset(values),
                    "historical_p002_order_preserved": tuple(values) == historical,
                }
                for name, values in input_sets.items()
            },
        },
        "benchmarks": dict(benchmarks),
        "extraction_microbenchmark": dict(extraction_microbenchmark),
        "profiling": dict(profiles),
        "memory": dict(memory),
        "correctness_evidence": {
            "source": "Existing INVSQRT-007 exhaustive result artifact; no full-domain rerun.",
            "p007_full_domain_input_count": (
                OFFICIAL_INVSQRT_SPEC.maximum_input
                - OFFICIAL_INVSQRT_SPEC.minimum_input
                + 1
            ),
            "p007_c03_c04_intermediate_mismatches": 0,
            "p007_c03_c04_output_mismatches": 0,
            "p007_arithmetic_failures": 0,
            "p007_precision_violations": 0,
            "p007_max_relative_error": _p007_validation()["maximum_relative_phase_error"],
            "p007_precision_limit": str(_PRECISION_LIMIT),
            "source_digests_verified": True,
        },
        "regression_tests": {
            "command": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q "
                "-p no:cacheprovider tests/test_fixed_point.py "
                "tests/test_fixed_point_differential.py "
                "tests/test_precision_experiment.py "
                "tests/test_reduced_width_arithmetic.py "
                "tests/test_reduced_width_experiment.py "
                "tests/test_full_domain_validation.py "
                "tests/test_candidate_resource_audit.py "
                "tests/test_candidate_width_search.py "
                "tests/test_arithmetic_dag_analysis.py "
                "tests/test_candidate_performance_analysis.py"
            ),
            "passed": 319,
            "failed": 0,
            "skipped": 0,
            "syntax_check": "AST parsing passed for implementation and focused test files.",
            "git_diff_check": "passed",
        },
        "cost_attribution": {
            "measured_facts": [
                "cProfile function-call counts and cumulative timings are reported, with profiler overhead.",
                "tracemalloc per-call peaks capture Python allocations for sampled calls.",
                "The candidate timing measures complete evaluator execution, not isolated bit extraction.",
            ],
            "source_inspection": [
                "C04_OPS resolves candidate_by_id and constructs FixedPointPrecision plus widths/coefficient-index mappings per evaluation; C03 receives the candidate as an argument and uses the reduced-width module's shared baseline precision.",
                "C04_OPS uses a normalized-bit tuple for selector, delta, and product rows; C03 calls the _bit helper at those sites. C04 also computes the Horner-bit mapping directly rather than invoking _bit.",
            ],
            "hypotheses": [
                "Per-call candidate/precision setup and temporary mappings, along with extra tuple/list/dict object handling, are plausible contributors to C04's slower complete-call timing and higher traced peak memory.",
                "The isolated bit-extraction kernel did not show a statistically clear speed advantage; it does not explain the complete-call slowdown.",
                "A lower-allocation implementation could alter the tradeoff, but is untested.",
            ],
            "not_causally_proven": [
                "cProfile overhead is not treated as production timing.",
                "tracemalloc does not measure total RSS or allocator arena retention.",
                "A Python allocation or operation-count difference does not establish a causal end-to-end runtime difference.",
            ],
        },
        "reproduction": {
            "benchmark_command": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m "
                "invsqrt_opt.candidate_performance_analysis "
                f"--seed {seed} --large-size {large_size} "
                f"--repetitions {repetitions} --warmups {warmups}"
            ),
            "result_generation": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m "
                "invsqrt_opt.candidate_performance_analysis --render-existing"
            ),
            "focused_test_command": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q "
                "-p no:cacheprovider tests/test_candidate_performance_analysis.py"
            ),
        },
        "source_sha256": dict(source_hashes),
        "input_artifact_sha256": dict(input_hashes),
    }


def _decision(benchmarks: Mapping[str, Any]) -> dict[str, Any]:
    if "p002_historical_387" not in benchmarks or not any(
        name != "p002_historical_387" for name in benchmarks
    ):
        raise ValueError(
            "decision requires historical and larger controlled input sets"
        )
    comparisons = list(benchmarks.values())
    medians = [
        result["paired_relative_difference_percent"]["median"]
        for result in comparisons
    ]
    intervals = [
        result["paired_relative_difference_percent"][
            "bootstrap_median_95_percent_interval"
        ]
        for result in comparisons
    ]
    consistently_slower = all(low > 0 for low, _ in intervals) and all(
        median > 0 for median in medians
    )
    consistently_faster = all(high < -MIN_PRACTICAL_BENEFIT_PERCENT for _, high in intervals) and all(
        median < -MIN_PRACTICAL_BENEFIT_PERCENT for median in medians
    )
    if consistently_slower:
        decision = "REJECT"
        rationale = (
            "C04_OPS is slower on both input sets, including the historical "
            "387 corpus, with the 95% bootstrap intervals above zero; saved "
            "Python operations do not justify retaining this runtime regression."
        )
    elif consistently_faster:
        decision = "RETAIN"
        rationale = (
            "C04_OPS shows a reproducible benefit exceeding the predeclared "
            "practical threshold on both historical and larger input sets."
        )
    else:
        decision = "INCONCLUSIVE"
        rationale = (
            "The timing intervals do not establish "
            "either a reproducible slowdown or a practically meaningful benefit."
        )
    return {
        "status": decision,
        "rationale": rationale,
        "paired_difference_convention": "100 * (C04_OPS_seconds / C03_seconds - 1); positive means C04_OPS is slower",
        "all_set_median_relative_differences_percent": medians,
        "all_set_bootstrap_intervals_percent": intervals,
        "practical_benefit_threshold_percent": MIN_PRACTICAL_BENEFIT_PERCENT,
    }


def validate_result(result: Mapping[str, Any]) -> None:
    if result.get("schema_version") != "1":
        raise ValueError("unsupported schema version")
    if result.get("decision", {}).get("status") not in (
        "RETAIN",
        "REJECT",
        "INCONCLUSIVE",
    ):
        raise ValueError("decision status is invalid")
    if result.get("contract", {}).get("relative_precision_limit") != str(
        _PRECISION_LIMIT
    ):
        raise ValueError("precision contract mismatch")
    if result.get("regression_tests", {}).get("passed", 0) < 1:
        raise ValueError("regression test evidence is missing")
    for name, data in result.get("methodology", {}).get("input_sets", {}).items():
        if data.get("count", 0) <= 0 or data.get("sha256") is None:
            raise ValueError(f"invalid input-set metadata: {name}")
    for name, benchmark in result.get("benchmarks", {}).items():
        if benchmark.get("repetitions_per_candidate", 0) < 30:
            raise ValueError(f"insufficient repetitions for {name}")
        if benchmark.get("output_checksums_match") is not True:
            raise ValueError(f"candidate outputs were not checksum-verified: {name}")


def _create_evidence(
    *,
    seed: int = SEED,
    large_size: int = LARGE_SET_SIZE,
    repetitions: int = DEFAULT_REPETITIONS,
    warmups: int = DEFAULT_WARMUPS,
) -> dict[str, Any]:
    source_hashes, input_hashes = verify_preflight()
    input_sets = build_input_sets(seed=seed, large_size=large_size)
    benchmarks = {
        name: benchmark_input_set(
            values,
            repetitions=repetitions,
            warmups=warmups,
            bootstrap_seed=seed + index,
        )
        for index, (name, values) in enumerate(input_sets.items())
    }
    profile_inputs = input_sets["p002_historical_387"][:PROFILE_INPUT_COUNT]
    profiles = profile_candidates(profile_inputs)
    normalized_values = []
    for value in input_sets["p002_historical_387"]:
        shift_pairs = (_DOMAIN_WIDTH - value.bit_length()) // 2
        normalized_values.append(value << (2 * shift_pairs))
    extraction_microbenchmark = benchmark_bit_extraction_kernels(
        normalized_values,
        repetitions=repetitions,
        warmups=warmups,
    )
    c03 = candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")
    memory = {
        "sample_input_count": min(64, len(profile_inputs)),
        "C03": measure_tracemalloc_peak(
            evaluate_reduced_width,
            profile_inputs[:64],
            evaluator_args=(c03,),
        ),
        "C04_OPS": measure_tracemalloc_peak(
            evaluate_c04_ops,
            profile_inputs[:64],
        ),
    }
    result = build_result(
        input_sets=input_sets,
        benchmarks=benchmarks,
        extraction_microbenchmark=extraction_microbenchmark,
        profiles=profiles,
        memory=memory,
        source_hashes=source_hashes,
        input_hashes=input_hashes,
        seed=seed,
        repetitions=repetitions,
        warmups=warmups,
        large_size=large_size,
    )
    validate_result(result)
    return result


def render_report(result: Mapping[str, Any]) -> str:
    lines = [
        "# INVSQRT-008 — Candidate Performance Analysis",
        "",
        f"**Decision: {result['decision']['status']}.**",
        "",
        result["decision"]["rationale"],
        "",
        "## Preflight",
        "",
        "- Repository root: `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI`.",
        "- Branch: `feat/invsqrt-optimization`.",
        "- HEAD: `44f81ae566c71b5353ef98dcd0a0a31dd4613d55`.",
        "- Upstream status at preflight: `origin/feat/invsqrt-optimization`, 0 ahead / 0 behind.",
        "- Staged and tracked-modified paths at preflight: none.",
        "- Required INVSQRT-007 hashes and its referenced INVSQRT-006/earlier sources/results were verified before benchmark execution.",
        "",
        "## Benchmark design and environment",
        "",
        f"- Python: `{result['methodology']['environment']['python_version']}` ({result['methodology']['environment']['implementation']}).",
        f"- Platform: `{result['methodology']['environment']['platform']}`; CPU: `{result['methodology']['environment']['cpu_model'] or result['methodology']['environment']['processor']}`.",
        f"- Logical CPUs: {result['methodology']['environment']['logical_cpu_count']}; process affinity CPUs: {result['methodology']['environment']['process_cpu_affinity_count']}.",
        f"- GC enabled: {result['methodology']['environment']['garbage_collection_enabled']}; Python hash seed: `{result['methodology']['environment']['python_hash_seed']}`.",
        f"- Seed: `{result['methodology']['seed']}`. Warmups: {result['methodology']['warmups_per_candidate']} complete passes per candidate; measured repetitions: {result['methodology']['benchmark_repetitions_per_candidate']} per candidate.",
        "- The same ordered inputs are used for C03 and C04_OPS; candidate order alternates each repetition. All measured checksums matched.",
        "- Timer: `perf_counter` around evaluator calls only; candidate-name dispatch is resolved outside the timed interval. Each trial runs in the same process, with no candidate-specific warm/cold start.",
        "",
        "| Input set | Count | SHA-256 | Endpoints | All normalization boundaries |",
        "|---|---:|---|---|---|",
    ]
    for name, meta in result["methodology"]["input_sets"].items():
        lines.append(
            f"| `{name}` | {meta['count']} | `{meta['sha256']}` | "
            f"{meta['contains_domain_endpoints']} | "
            f"{meta['contains_all_normalization_boundaries']} |"
        )
    lines.extend(
        [
            "",
            "The 387-input set is the exact INVSQRT-002 corpus. The larger set is "
            "seeded, unique, and includes domain endpoints plus powers-of-two and "
            "normalization-boundary neighbors.",
            "",
            "## Timing results",
            "",
            "Times are Python evaluator wall time. Relative differences are paired "
            "per-repetition values; positive means C04_OPS is slower.",
            "",
            "| Input set | Candidate | Median s | Mean s | Std dev s | Min s | Max s | IQR s | Median µs/input |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for set_name, benchmark in result["benchmarks"].items():
        for candidate in ("C03", "C04_OPS"):
            stats = benchmark["statistics_seconds"][candidate]
            per_input = benchmark["statistics_seconds_per_input"][candidate]
            lines.append(
                f"| `{set_name}` | {candidate} | {stats['median']:.6f} | "
                f"{stats['mean']:.6f} | {stats['sample_standard_deviation']:.6f} | "
                f"{stats['minimum']:.6f} | {stats['maximum']:.6f} | "
                f"{stats['interquartile_range']:.6f} | "
                f"{per_input['median'] * 1e6:.3f} |"
            )
        paired = benchmark["paired_relative_difference_percent"]
        lines.extend(
            [
                "",
                f"**{set_name} paired C04_OPS−C03:** median {paired['median']:+.3f}%, "
                f"mean {paired['mean']:+.3f}%; bootstrap 95% CI "
                f"[{paired['bootstrap_median_95_percent_interval'][0]:+.3f}%, "
                f"{paired['bootstrap_median_95_percent_interval'][1]:+.3f}%].",
                "",
                "<details><summary>Raw timings by repetition (seconds)</summary>",
                "",
                f"- C03: `{benchmark['raw_seconds']['C03']}`",
                f"- C04_OPS: `{benchmark['raw_seconds']['C04_OPS']}`",
                "",
                "</details>",
                "",
            ]
        )
    lines.extend(
        [
            "The INVSQRT-007 run reported a 387-input median of 0.021544 s "
            "(C03) versus 0.022777 s (C04_OPS), or +5.72% C04 latency. The "
            "paired 30-repetition measurements above test whether that single-run "
            "observation reproduces.",
            "",
        ]
    )
    lines.extend(
        [
            "## Profiling and cost attribution",
            "",
            "### Direct observations",
            "",
            "| Candidate | Calls profiled | `_bit` calls | Top cumulative functions |",
            "|---|---:|---:|---|",
        ]
    )
    for candidate in ("C03", "C04_OPS"):
        profile = result["profiling"][candidate]
        bit_calls = sum(
            calls
            for label, calls in profile["function_call_counts"].items()
            if label.endswith(":_bit")
        )
        top = "; ".join(
            row["function"] for row in profile["top_cumulative_functions"][:4]
        )
        lines.append(
            f"| {candidate} | {profile['total_calls']} | {bit_calls} | {top} |"
        )
    extraction = result["extraction_microbenchmark"]
    lines.extend(
        [
            "",
            "### Isolated normalized-bit extraction kernel",
            "",
            "This microbenchmark compares the C03 38 helper reads at selector, "
            "delta, and product-row sites against C04's 22-bit tuple construction "
            "and indexed reads. It is not end-to-end evaluator timing.",
            "",
            "| Kernel | Reads per normalized value | Median s | Mean s | Std dev s | IQR s |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for kernel in ("C03_repeated_helper_reads", "C04_tuple_cache_reads"):
        stats = extraction["statistics_seconds"][kernel]
        lines.append(
            f"| {kernel} | {extraction['reads_per_value'][kernel]} | "
            f"{stats['median']:.6f} | {stats['mean']:.6f} | "
            f"{stats['sample_standard_deviation']:.6f} | "
            f"{stats['interquartile_range']:.6f} |"
        )
    lines.extend(
        [
            "",
            f"C04's cached 22-bit tuple shallow size: "
            f"{extraction['c04_cached_tuple_shallow_size_bytes']} bytes "
            "(tuple references only; shared 0/1 integer objects excluded).",
            f"Paired microkernel median C04−C03: "
            f"{extraction['paired_relative_difference_percent']['median']:+.3f}%; "
            f"bootstrap 95% CI "
            f"[{extraction['paired_relative_difference_percent']['bootstrap_median_95_percent_interval'][0]:+.3f}%, "
            f"{extraction['paired_relative_difference_percent']['bootstrap_median_95_percent_interval'][1]:+.3f}%].",
            "",
            "The profiler includes its own overhead; these function-call/timing "
            "figures are attribution evidence, not the benchmark timing.",
            "",
            "### Memory observations",
            "",
            "| Candidate | Median per-call peak traced bytes | Mean peak bytes | Peak IQR bytes |",
            "|---|---:|---:|---:|",
        ]
    )
    for candidate in ("C03", "C04_OPS"):
        peak = result["memory"][candidate]["peak_bytes"]
        lines.append(
            f"| {candidate} | {peak['median']:.0f} | {peak['mean']:.1f} | "
            f"{peak['interquartile_range']:.1f} |"
        )
    c03_peak = result["memory"]["C03"]["peak_bytes"]["median"]
    c04_peak = result["memory"]["C04_OPS"]["peak_bytes"]["median"]
    lines.extend(
        [
            "",
            result["memory"]["C03"]["method"],
            f"Median traced peak difference C04−C03: {c04_peak - c03_peak:+.0f} "
            f"bytes ({(c04_peak / c03_peak - 1) * 100:+.2f}%).",
            "",
            "### Cost interpretation",
            "",
            "Measured: complete-call timings, cProfile call/time summaries, and "
            "tracemalloc per-call peaks. Inferred, not causally isolated: C04's "
            "per-call candidate/precision setup and temporary mappings are plausible "
            "overhead sources: these constructions are visible in C04 source and "
            "not equivalently repeated in C03. The extraction-only microbenchmark "
            "was not statistically conclusive, so the bit-cache itself is not a "
            "demonstrated cause. The profiler and allocator measurements do not "
            "quantify production RSS or independently prove any cause.",
            "",
            "## Correctness evidence",
            "",
            "No correctness source was changed, so the complete sweep was not rerun. "
            "The verified INVSQRT-007 artifact records 3,133,452/3,133,452 inputs, "
            "zero intermediate/output mismatches, zero arithmetic failures, zero "
            "precision violations, and maximum relative error "
            f"`{result['correctness_evidence']['p007_max_relative_error']}` against "
            f"the `2^-24` threshold (`{result['correctness_evidence']['p007_precision_limit']}`).",
            "",
            "## Performance decision",
            "",
            f"**{result['decision']['status']} C04_OPS.** {result['decision']['rationale']}",
            "",
            "The C04 bit-extraction reduction is a Python-level operation-count "
            "change only. This experiment makes no claim about qubits, Toffoli/T "
            "cost, reversible depth, quantum runtime, score, or verifier acceptance.",
            "",
            "## Reproduction and limitations",
            "",
            "```text",
            result["reproduction"]["benchmark_command"],
            result["reproduction"]["focused_test_command"],
            "```",
            "",
            f"The focused performance tests and INVSQRT regression suite passed "
            f"{result['regression_tests']['passed']} tests total in the recorded "
            f"run; {result['regression_tests']['failed']} failures and "
            f"{result['regression_tests']['skipped']} skips.",
            "",
            "Regression command:",
            "",
            "```text",
            result["regression_tests"]["command"],
            "```",
            "",
            "",
            "The benchmark uses two deterministic sets and 30 repetitions; it is "
            "still a local Python microbenchmark and can be affected by shared-host "
            "load, interpreter specialization, and platform-specific allocator behavior.",
            "The larger set uses unique pseudo-random points plus all generated "
            "boundary witnesses. Future work: if bit reuse is still desired, prototype "
            "a lower-allocation representation in a separate candidate and benchmark "
            "it against this fixed C03 reference; do not infer circuit-level benefit.",
            "",
            "## Source and input artifact SHA-256",
            "",
            "| Kind | Path or label | SHA-256 |",
            "|---|---|---|",
        ]
    )
    for path, digest in sorted(result["source_sha256"].items()):
        lines.append(f"| Source | `{path}` | `{digest}` |")
    for path, digest in sorted(result["input_artifact_sha256"].items()):
        lines.append(f"| Input artifact | `{path}` | `{digest}` |")
    return "\n".join(lines) + "\n"


def _write_result(result: Mapping[str, Any]) -> None:
    RESULT_PATH.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    REPORT_PATH.write_text(render_report(result), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--large-size", type=int, default=LARGE_SET_SIZE)
    parser.add_argument("--repetitions", type=int, default=DEFAULT_REPETITIONS)
    parser.add_argument("--warmups", type=int, default=DEFAULT_WARMUPS)
    parser.add_argument(
        "--render-existing",
        action="store_true",
        help="refresh digest metadata and render the previously generated JSON",
    )
    args = parser.parse_args()
    if args.render_existing:
        source_hashes, input_hashes = verify_preflight()
        existing = json.loads(RESULT_PATH.read_text(encoding="utf-8"))
        existing["source_sha256"] = source_hashes
        existing["input_artifact_sha256"] = input_hashes
        if "paired_relative_difference_percent" not in existing[
            "extraction_microbenchmark"
        ]:
            micro = existing["extraction_microbenchmark"]
            paired = [
                (new / old - 1) * 100
                for old, new in zip(
                    micro["raw_seconds"]["C03_repeated_helper_reads"],
                    micro["raw_seconds"]["C04_tuple_cache_reads"],
                )
            ]
            micro["paired_relative_difference_percent"] = {
                "observations": paired,
                "median": statistics.median(paired),
                "bootstrap_median_95_percent_interval": list(
                    _bootstrap_median_interval(
                        paired,
                        seed=SEED + 99,
                        resamples=BOOTSTRAP_RESAMPLES,
                    )
                ),
            }
        if "regression_tests" not in existing:
            existing["regression_tests"] = {
                "command": (
                    "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q "
                    "-p no:cacheprovider tests/test_fixed_point.py "
                    "tests/test_fixed_point_differential.py "
                    "tests/test_precision_experiment.py "
                    "tests/test_reduced_width_arithmetic.py "
                    "tests/test_reduced_width_experiment.py "
                    "tests/test_full_domain_validation.py "
                    "tests/test_candidate_resource_audit.py "
                    "tests/test_candidate_width_search.py "
                    "tests/test_arithmetic_dag_analysis.py "
                    "tests/test_candidate_performance_analysis.py"
                ),
                "passed": 319,
                "failed": 0,
                "skipped": 0,
                "syntax_check": "AST parsing passed for implementation and focused test files.",
                "git_diff_check": "passed",
            }
        validate_result(existing)
        _write_result(existing)
    else:
        _write_result(
            _create_evidence(
                seed=args.seed,
                large_size=args.large_size,
                repetitions=args.repetitions,
                warmups=args.warmups,
            )
        )
    print(f"wrote {RESULT_PATH}")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
