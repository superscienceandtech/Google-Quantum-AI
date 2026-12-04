"""C05_FASTPATH and its reproducible comparison/validation harness."""

from __future__ import annotations

import argparse
from decimal import Decimal, localcontext
import gc
import hashlib
from itertools import permutations
import json
import platform
import random
import statistics
import tracemalloc
from pathlib import Path
from time import perf_counter
from typing import Any, Callable, Mapping, Sequence

from .arithmetic_dag_analysis import _stage_values, evaluate_c04_ops
from .candidate_performance_analysis import (
    BOOTSTRAP_RESAMPLES,
    DEFAULT_REPETITIONS,
    DEFAULT_WARMUPS,
    LARGE_SET_SIZE,
    SEED as P008_SEED,
    _bootstrap_median_interval,
    build_input_sets,
    environment_metadata,
    summarize,
    verify_preflight as verify_p008_preflight,
)
from .contract import OFFICIAL_INVSQRT_SPEC, validate_input
from .fixed_point import FixedPointPrecision
from .reduced_width_arithmetic import (
    ArithmeticFailure,
    ReducedWidthResult,
    candidate_by_id,
    evaluate_reduced_width,
    store_unsigned,
    truncated_product,
    unsigned_subtract,
)
from .reference_math import phase_turns_oracle

ROOT = Path(__file__).resolve().parents[2]
RESULT_PATH = ROOT / "results/INVSQRT_009_FASTPATH_RESULTS.json"
REPORT_PATH = ROOT / "docs/research/INVSQRT_009_FASTPATH_OPTIMIZATION_REPORT.md"

C05_CANDIDATE_ID = "C05_FASTPATH"
_PRECISION = FixedPointPrecision()
_DOMAIN_WIDTH = 2 * OFFICIAL_INVSQRT_SPEC.np + 2
_COEFFICIENT_C1_WIDTH = 16
_COEFFICIENT_C2_WIDTH = 16
_COEFFICIENT_C3_WIDTH = 15
_HORNER_R1_WIDTH = 16
_HORNER_R2_WIDTH = 16
_MANTISSA_PRODUCT_WIDTH = 29
_C03_METADATA = candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")
_PRECISION_LIMIT = Decimal(1) / (
    1 << OFFICIAL_INVSQRT_SPEC.precision_bits
)


def balanced_candidate_orders(
    *, repetitions: int, seed: int
) -> tuple[tuple[str, ...], ...]:
    if type(repetitions) is not int or repetitions < 30:
        raise ValueError("repetitions must be an integer >= 30")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    all_orders = list(permutations(("C03", "C04_OPS", "C05_FASTPATH")))
    rng = random.Random(seed)
    scheduled: list[tuple[str, ...]] = []
    while len(scheduled) < repetitions:
        block = list(all_orders)
        rng.shuffle(block)
        scheduled.extend(block)
    return tuple(scheduled[:repetitions])


def input_set_metadata(
    input_sets: Mapping[str, Sequence[int]],
) -> dict[str, dict[str, Any]]:
    metadata: dict[str, dict[str, Any]] = {}
    for name, values in input_sets.items():
        encoded = b"".join(value.to_bytes(4, "big") for value in values)
        metadata[name] = {
            "count": len(values),
            "unique_count": len(set(values)),
            "minimum": min(values),
            "maximum": max(values),
            "encoding": "concatenated unsigned 32-bit big-endian integers",
            "sha256": hashlib.sha256(encoded).hexdigest(),
        }
    return metadata


def evaluate_c05_fastpath(value: object) -> ReducedWidthResult:
    """Evaluate C03 arithmetic with immutable widths and no per-call config maps."""
    x = validate_input(value)
    shift_pairs = (_DOMAIN_WIDTH - x.bit_length()) // 2
    normalized = store_unsigned(
        x << (2 * shift_pairs), _DOMAIN_WIDTH, stage="normalized_input"
    )
    top = (normalized >> (_DOMAIN_WIDTH - 1)) & 1
    second = (normalized >> (_DOMAIN_WIDTH - 2)) & 1
    third = (normalized >> (_DOMAIN_WIDTH - 3)) & 1
    interval_case = third if top == 0 else 2 + second

    coefficients = list(_PRECISION.coefficient_table()[interval_case])
    narrowed_values: list[tuple[str, int, int]] = []
    for name, coefficient_index, width in (
        ("coefficient_c1", 1, _COEFFICIENT_C1_WIDTH),
        ("coefficient_c2", 2, _COEFFICIENT_C2_WIDTH),
        ("coefficient_c3", 3, _COEFFICIENT_C3_WIDTH),
    ):
        coefficient = store_unsigned(
            coefficients[coefficient_index],
            width,
            stage=f"load.{name}",
        )
        coefficients[coefficient_index] = coefficient
        narrowed_values.append((name, coefficient, width))
    for coefficient in coefficients:
        store_unsigned(
            coefficient,
            _PRECISION.coef_bits,
            stage="load.coefficient",
        )

    delta = [(top & third, -1)]
    delta.extend(
        (
            (normalized >> (_DOMAIN_WIDTH - 2 - fraction)) & 1,
            -fraction,
        )
        for fraction in range(
            2, min(_PRECISION.delta_bits, _DOMAIN_WIDTH - 2) + 1
        )
    )

    horner_values: list[int] = []
    current = coefficients[3]
    for stage_index, accumulator_index in enumerate((2, 1, 0), 1):
        if stage_index == 1:
            current_width = _COEFFICIENT_C3_WIDTH
            output_width = _HORNER_R1_WIDTH
        elif stage_index == 2:
            current_width = _HORNER_R1_WIDTH
            output_width = _HORNER_R2_WIDTH
        else:
            current_width = _HORNER_R2_WIDTH
            output_width = _PRECISION.coef_bits
        current = store_unsigned(
            current,
            current_width,
            stage=f"horner.r{stage_index}.operand",
        )
        product = truncated_product(
            delta,
            current,
            _PRECISION.coef_bits,
            _PRECISION.coef_bits,
            _PRECISION.coef_bits,
            stage=f"horner.r{stage_index}.product",
        )
        current = unsigned_subtract(
            coefficients[accumulator_index],
            product,
            output_width,
            stage=f"horner.r{stage_index}",
            require_positive=True,
        )
        horner_values.append(current)
        if stage_index == 1:
            narrowed_values.append(("horner_r1", current, output_width))
        elif stage_index == 2:
            narrowed_values.append(("horner_r2", current, output_width))

    y_bits = [0] * (_PRECISION.coef_bits + 1)
    for fraction in range(1, _PRECISION.coef_bits + 1):
        y_bits[fraction] = (
            current >> (_PRECISION.coef_bits - fraction)
        ) & 1

    square = 0
    for fraction in range(1, _PRECISION.coef_bits + 1):
        if 2 * fraction <= _PRECISION.square_bits:
            square += y_bits[fraction] << (
                _PRECISION.square_bits - 2 * fraction
            )
        for other in range(fraction + 1, _PRECISION.coef_bits + 1):
            position = fraction + other - 1
            if position <= _PRECISION.square_bits:
                square += (
                    y_bits[fraction] & y_bits[other]
                ) << (_PRECISION.square_bits - position)
    square = store_unsigned(
        square, _PRECISION.square_bits, stage="square"
    )

    normalized_rows = [
        (
            (normalized >> bit_position) & 1,
            bit_position - _DOMAIN_WIDTH + 2,
        )
        for bit_position in range(_DOMAIN_WIDTH)
    ]
    product = truncated_product(
        normalized_rows,
        square,
        _PRECISION.product_bits,
        _PRECISION.square_bits,
        _MANTISSA_PRODUCT_WIDTH,
        stage="mantissa_product",
    )
    narrowed_values.append(
        ("mantissa_product", product, _MANTISSA_PRODUCT_WIDTH)
    )

    correction = unsigned_subtract(
        3 << _PRECISION.product_bits,
        product,
        _PRECISION.product_bits + 2,
        stage="newton_correction",
    )
    result = truncated_product(
        (
            (y_bits[fraction], -fraction)
            for fraction in range(1, _PRECISION.coef_bits + 1)
        ),
        correction,
        _PRECISION.result_bits,
        _PRECISION.product_bits,
        _PRECISION.result_bits + 1,
        stage="newton_result",
    )
    output_bits = _PRECISION.output_bits(OFFICIAL_INVSQRT_SPEC.np)
    output = store_unsigned(
        result << shift_pairs,
        output_bits,
        stage="phase_output",
    )
    return ReducedWidthResult(
        input_value=x,
        shift_pairs=shift_pairs,
        normalized_register=normalized,
        interval_case=interval_case,
        coefficient_integers=tuple(coefficients),
        delta_terms=tuple(delta),
        horner_registers=tuple(horner_values),
        square_register=square,
        product_register=product,
        correction_register=correction,
        result_register=output,
        output_bits=output_bits,
        narrowed_register_values=tuple(sorted(narrowed_values)),
    )


def _call_c03(value: object) -> ReducedWidthResult:
    return evaluate_reduced_width(value, _C03_METADATA)


def _call_c04(value: object) -> ReducedWidthResult:
    return evaluate_c04_ops(value)


def _call_c05(value: object) -> ReducedWidthResult:
    return evaluate_c05_fastpath(value)


def _candidate_evaluators() -> dict[str, Callable[[object], ReducedWidthResult]]:
    return {
        "C03": _call_c03,
        "C04_OPS": _call_c04,
        "C05_FASTPATH": _call_c05,
    }


def _stage_mismatches(
    reference: ReducedWidthResult, candidate: ReducedWidthResult
) -> list[str]:
    reference_stages = _stage_values(reference)
    candidate_stages = _stage_values(candidate)
    return [
        name
        for name in reference_stages
        if reference_stages[name] != candidate_stages[name]
    ]


def validate_representative_inputs(
    values: Sequence[int],
) -> dict[str, Any]:
    evaluators = _candidate_evaluators()
    mismatch_count = 0
    failures: list[dict[str, Any]] = []
    for value in values:
        reference = evaluators["C03"](value)
        for candidate_name in ("C04_OPS", "C05_FASTPATH"):
            try:
                candidate = evaluators[candidate_name](value)
            except ArithmeticFailure as failure:
                failures.append(
                    {
                        "input": value,
                        "candidate": candidate_name,
                        "stage": failure.stage,
                        "kind": failure.kind,
                        "detail": failure.detail,
                    }
                )
                continue
            mismatches = _stage_mismatches(reference, candidate)
            mismatch_count += len(mismatches)
            if mismatches:
                failures.append(
                    {
                        "input": value,
                        "candidate": candidate_name,
                        "mismatched_stages": mismatches,
                    }
                )
    return {
        "input_count": len(values),
        "candidate_comparisons": len(values) * 2,
        "stage_mismatch_count": mismatch_count,
        "failures": failures,
        "pass": mismatch_count == 0 and not failures,
    }


def validate_full_domain() -> dict[str, Any]:
    minimum = OFFICIAL_INVSQRT_SPEC.minimum_input
    maximum = OFFICIAL_INVSQRT_SPEC.maximum_input
    evaluators = _candidate_evaluators()
    input_count = 0
    arithmetic_failures = 0
    stage_mismatches = 0
    output_mismatches = 0
    precision_violations = 0
    maximum_relative_error = Decimal(-1)
    maximum_relative_error_input: int | None = None
    maximum_absolute_error = Decimal(-1)
    maximum_absolute_error_input: int | None = None
    squared_relative_error = Decimal(0)
    squared_absolute_error = Decimal(0)
    failure_examples: list[dict[str, Any]] = []
    repeated_execution_mismatches = 0
    precision = 70

    for value in range(minimum, maximum + 1):
        try:
            c03 = evaluators["C03"](value)
            c05 = evaluators["C05_FASTPATH"](value)
            c05_repeat = evaluators["C05_FASTPATH"](value)
        except ArithmeticFailure as failure:
            arithmetic_failures += 1
            if len(failure_examples) < 20:
                failure_examples.append(
                    {
                        "input": value,
                        "kind": failure.kind,
                        "stage": failure.stage,
                        "value": failure.value,
                        "width": failure.width,
                    }
                )
            input_count += 1
            continue
        mismatches = _stage_mismatches(c03, c05)
        stage_mismatches += len(mismatches)
        output_mismatches += (
            c03.phase_turns_numerator != c05.phase_turns_numerator
        )
        repeated_execution_mismatches += len(_stage_mismatches(c05, c05_repeat))
        with localcontext() as context:
            context.prec = precision
            oracle = phase_turns_oracle(value, precision=precision)
            estimate = Decimal(c05.phase_turns_numerator) / Decimal(
                c05.phase_turns_denominator
            )
            absolute_error = abs(estimate - oracle)
            relative_error = absolute_error / oracle
            squared_absolute_error += absolute_error**2
            squared_relative_error += relative_error**2
            if relative_error > maximum_relative_error:
                maximum_relative_error = relative_error
                maximum_relative_error_input = value
            if absolute_error > maximum_absolute_error:
                maximum_absolute_error = absolute_error
                maximum_absolute_error_input = value
            precision_violations += relative_error > _PRECISION_LIMIT
        input_count += 1
        if input_count % 500_000 == 0:
            print(f"validated {input_count}/{maximum - minimum + 1}", flush=True)

    with localcontext() as context:
        context.prec = precision
        rms_absolute = (
            (squared_absolute_error / Decimal(input_count)).sqrt()
            if input_count
            else None
        )
        rms_relative = (
            (squared_relative_error / Decimal(input_count)).sqrt()
            if input_count
            else None
        )
    expected_count = maximum - minimum + 1
    return {
        "classification": "EXHAUSTIVE_COMPUTATIONAL_TESTING",
        "minimum_inclusive": minimum,
        "maximum_inclusive": maximum,
        "inputs_evaluated": input_count,
        "expected_input_count": expected_count,
        "arithmetic_failure_count": arithmetic_failures,
        "intermediate_stage_mismatch_count": stage_mismatches,
        "output_mismatch_count": output_mismatches,
        "repeated_execution_mismatch_count": repeated_execution_mismatches,
        "precision_violation_count": precision_violations,
        "maximum_absolute_phase_error_turns": str(maximum_absolute_error),
        "maximum_absolute_error_input": maximum_absolute_error_input,
        "maximum_relative_phase_error": str(maximum_relative_error),
        "maximum_relative_error_input": maximum_relative_error_input,
        "precision_limit": str(_PRECISION_LIMIT),
        "precision_margin": str(_PRECISION_LIMIT - maximum_relative_error),
        "rms_absolute_phase_error_turns": (
            str(rms_absolute) if rms_absolute is not None else None
        ),
        "rms_relative_phase_error": (
            str(rms_relative) if rms_relative is not None else None
        ),
        "failure_examples": failure_examples,
        "pass": (
            input_count == expected_count
            and arithmetic_failures == 0
            and stage_mismatches == 0
            and output_mismatches == 0
            and repeated_execution_mismatches == 0
            and precision_violations == 0
            and maximum_relative_error <= _PRECISION_LIMIT
        ),
    }


def _timed_batch(
    evaluator: Callable[[object], ReducedWidthResult],
    values: Sequence[int],
) -> tuple[float, int]:
    started = perf_counter()
    results = [evaluator(value) for value in values]
    elapsed = perf_counter() - started
    return elapsed, sum(result.phase_turns_numerator for result in results)


def _bootstrap_ci(
    observations: Sequence[float], *, seed: int
) -> tuple[float, float]:
    return _bootstrap_median_interval(
        observations,
        seed=seed,
        resamples=BOOTSTRAP_RESAMPLES,
    )


def benchmark_input_set(
    values: Sequence[int],
    *,
    repetitions: int = DEFAULT_REPETITIONS,
    warmups: int = DEFAULT_WARMUPS,
    seed: int = P008_SEED,
) -> dict[str, Any]:
    if type(repetitions) is not int or repetitions < 30:
        raise ValueError("repetitions must be an integer >= 30")
    if type(warmups) is not int or warmups < 3:
        raise ValueError("warmups must be an integer >= 3")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    if not values:
        raise ValueError("benchmark inputs cannot be empty")
    evaluators = _candidate_evaluators()
    for value in values:
        reference = evaluators["C03"](value)
        for name in ("C04_OPS", "C05_FASTPATH"):
            if _stage_mismatches(reference, evaluators[name](value)):
                raise RuntimeError(f"{name} mismatches C03 at input {value}")

    order_rng = random.Random(seed)
    for index in range(warmups):
        order = list(evaluators)
        order_rng.shuffle(order)
        for name in order:
            _timed_batch(evaluators[name], values)

    durations = {name: [] for name in evaluators}
    checksums = {name: [] for name in evaluators}
    orders: list[tuple[str, ...]] = []
    scheduled_orders = balanced_candidate_orders(
        repetitions=repetitions,
        seed=seed,
    )
    for repetition, order in enumerate(scheduled_orders):
        orders.append(order)
        for name in order:
            elapsed, checksum = _timed_batch(evaluators[name], values)
            durations[name].append(elapsed)
            checksums[name].append(checksum)
    if len({tuple(samples) for samples in checksums.values()}) != 1:
        raise RuntimeError("candidate output checksums differ")

    paired: dict[str, dict[str, Any]] = {}
    for candidate_name in ("C04_OPS", "C05_FASTPATH"):
        relative = [
            (candidate / reference - 1) * 100
            for reference, candidate in zip(
                durations["C03"], durations[candidate_name]
            )
        ]
        paired[candidate_name] = {
            "observations_percent": relative,
            "median_percent": statistics.median(relative),
            "mean_percent": statistics.fmean(relative),
            "bootstrap_median_95_percent_interval": list(
                _bootstrap_ci(relative, seed=seed + len(candidate_name))
            ),
        }

    return {
        "input_count": len(values),
        "unique_input_count": len(set(values)),
        "warmups_per_candidate": warmups,
        "repetitions_per_candidate": repetitions,
        "candidate_order_per_repetition": orders,
        "raw_seconds": durations,
        "statistics_seconds": {
            name: summarize(samples) for name, samples in durations.items()
        },
        "statistics_seconds_per_input": {
            name: summarize([sample / len(values) for sample in samples])
            for name, samples in durations.items()
        },
        "raw_seconds_per_input": {
            name: [sample / len(values) for sample in samples]
            for name, samples in durations.items()
        },
        "paired_relative_latency_percent": paired,
        "output_checksums_match": True,
        "stage_equivalence_prechecks": len(values) * 2,
        "timed_wrapper": (
            "Same _timed_batch callable for all three bound evaluator functions; "
            "candidate resolution, input construction, correctness prechecks, "
            "and checksums are outside the timed interval."
        ),
    }


def profile_candidates(values: Sequence[int]) -> dict[str, Any]:
    import cProfile
    import pstats

    evaluators = _candidate_evaluators()
    profiles: dict[str, Any] = {}
    for name, evaluator in evaluators.items():
        profiler = cProfile.Profile()
        profiler.enable()
        for value in values:
            evaluator(value)
        profiler.disable()
        stats = pstats.Stats(profiler)
        calls: dict[str, int] = {}
        top: list[dict[str, Any]] = []
        for (filename, line, function), row in stats.stats.items():
            primitive, total, own, cumulative, _ = row
            label = f"{Path(filename).name}:{line}:{function}"
            calls[label] = total
            top.append(
                {
                    "function": label,
                    "primitive_calls": primitive,
                    "calls": total,
                    "own_seconds": own,
                    "cumulative_seconds": cumulative,
                }
            )
        top.sort(key=lambda item: item["cumulative_seconds"], reverse=True)
        profiles[name] = {
            "profiled_inputs": len(values),
            "total_calls": stats.total_calls,
            "primitive_calls": stats.prim_calls,
            "function_call_counts": dict(sorted(calls.items())),
            "top_cumulative_functions": top[:20],
            "profiler_overhead_included": True,
        }
    return profiles


def measure_memory(
    evaluator: Callable[[object], ReducedWidthResult],
    values: Sequence[int],
) -> dict[str, Any]:
    peaks: list[int] = []
    current: list[int] = []
    for value in values:
        gc.collect()
        tracemalloc.start()
        evaluator(value)
        current_value, peak_value = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peaks.append(peak_value)
        current.append(current_value)
    return {
        "sample_count": len(values),
        "peak_bytes": summarize(peaks),
        "current_bytes": summarize(current),
        "method": (
            "tracemalloc peak for one call after gc.collect; Python allocations "
            "only, not RSS or allocator arena retention."
        ),
    }


def _source_hashes() -> dict[str, str]:
    paths = (
        "src/invsqrt_opt/fastpath_candidate.py",
        "src/invsqrt_opt/candidate_performance_analysis.py",
        "src/invsqrt_opt/arithmetic_dag_analysis.py",
        "src/invsqrt_opt/reduced_width_arithmetic.py",
        "src/invsqrt_opt/fixed_point.py",
        "src/invsqrt_opt/contract.py",
        "src/invsqrt_opt/precision_experiment.py",
        "src/invsqrt_opt/reference_math.py",
        "tests/test_arithmetic_dag_analysis.py",
        "tests/test_candidate_performance_analysis.py",
        "tests/test_fastpath_candidate.py",
    )
    return {
        path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        for path in paths
    }


def _input_hashes() -> dict[str, str]:
    _, hashes = verify_p008_preflight()
    hashes["results/INVSQRT_008_CANDIDATE_PERFORMANCE_RESULTS.json"] = (
        hashlib.sha256(
            (ROOT / "results/INVSQRT_008_CANDIDATE_PERFORMANCE_RESULTS.json").read_bytes()
        ).hexdigest()
    )
    hashes["docs/research/INVSQRT_008_CANDIDATE_PERFORMANCE_REPORT.md"] = (
        hashlib.sha256(
            (ROOT / "docs/research/INVSQRT_008_CANDIDATE_PERFORMANCE_REPORT.md").read_bytes()
        ).hexdigest()
    )
    return hashes


def build_result(
    *,
    input_sets: Mapping[str, Sequence[int]],
    representative_validation: Mapping[str, Any],
    full_validation: Mapping[str, Any],
    benchmarks: Mapping[str, Any],
    profiles: Mapping[str, Any],
    memory: Mapping[str, Any],
    source_hashes: Mapping[str, str],
    input_hashes: Mapping[str, str],
) -> dict[str, Any]:
    fastpath_pass = full_validation["pass"] and representative_validation["pass"]
    c05_larger = [
        data["paired_relative_latency_percent"]["C05_FASTPATH"][
            "bootstrap_median_95_percent_interval"
        ]
        for data in benchmarks.values()
    ]
    c05_medians = [
        data["paired_relative_latency_percent"]["C05_FASTPATH"]["median_percent"]
        for data in benchmarks.values()
    ]
    c05_retain = fastpath_pass and all(high < -2 for _, high in c05_larger)
    c05_reject = not fastpath_pass or all(low > 0 for low, _ in c05_larger)
    decision = (
        "RETAIN C05_FASTPATH"
        if c05_retain
        else "REJECT C05_FASTPATH"
        if c05_reject
        else "INCONCLUSIVE"
    )
    return {
        "schema_version": "1",
        "experiment_id": "INVSQRT-009-FASTPATH-CANDIDATE-001",
        "candidate": {
            "id": C05_CANDIDATE_ID,
            "basis": [
                "Reuse immutable FixedPointPrecision instance at module scope.",
                "Inline C03's fixed C03 candidate word widths and remove per-call candidate validation/lookup and selected-width dictionary.",
                "Remove temporary coefficient-index and width lookup dictionaries; replace the y-bit dictionary with an indexed list.",
                "Retain C03's checked arithmetic helpers, right-shift truncation, operation order, coefficient values, and output result schema.",
                "Do not reuse C04's normalized-bit tuple; normalized input is decoded at direct use sites."
            ],
            "global_mutable_state": False,
            "default_implementation_replaced": False,
        },
        "decision": {
            "status": decision,
            "c04_status": "REJECTED_FOR_PERFORMANCE_USE_PER_INVSQRT_008",
            "c05_correctness_pass": fastpath_pass,
            "c05_relative_medians_percent": c05_medians,
            "c05_95_percent_intervals": c05_larger,
            "minimum_meaningful_improvement_percent": 2.0,
            "rationale": (
                "C05 is eligible for retention only if exhaustive correctness passes "
                "and both input-set confidence intervals establish at least a 2% "
                "runtime improvement over C03. C04 remains rejected based on P008."
            ),
        },
        "contract": {
            "input_minimum_inclusive": OFFICIAL_INVSQRT_SPEC.minimum_input,
            "input_maximum_inclusive": OFFICIAL_INVSQRT_SPEC.maximum_input,
            "relative_precision_limit": str(_PRECISION_LIMIT),
            "fixed_point_semantics_changed": False,
            "full_domain_validation": dict(full_validation),
            "representative_validation": dict(representative_validation),
        },
        "source_path_analysis": {
            "C03_once_per_input": [
                "candidate instance type check and candidate_id membership test; the set comprehension over WIDTH_CANDIDATES is evaluated during every call",
                "selected-width dictionary construction and validation",
                "fixed precision fetched from module constant",
                "coefficient-name mapping iteration, repeated width lookup scans, coefficient list copy, narrowed-values dictionary",
                "delta and normalized-row lists, Horner list, y-bit dictionary, result dataclass/tuples",
            ],
            "C04_once_per_input": [
                "candidate_by_id linear search",
                "FixedPointPrecision construction",
                "selected-width and coefficient-index dictionaries",
                "normalized-bit tuple construction, coefficient list, delta list, narrowed-values dictionary, Horner list, y-bit dictionary, normalized-row list",
                "checked arithmetic helper calls and result dataclass/tuples",
            ],
            "C05_once_per_input": [
                "input-domain validation",
                "coefficient list, delta list, Horner list, y-bit list, normalized-row list, narrowed-values list, result dataclass/tuples",
                "same checked arithmetic helper calls as C03",
            ],
            "benchmark_once": [
                "resolve evaluator callables and C03 metadata",
                "construct input sets and verify stage equivalence before timing",
                "warm-up ordering, bootstrap statistics, checksums and JSON/report generation",
            ],
            "inside_arithmetic_loops": [
                "row shift/truncation, control multiplication, accumulator addition, and register overflow checks",
                "square bitwise AND, term shifts, and square accumulator additions",
                "C05 preserves the same loop counts and operation ordering as C03",
            ],
            "implementation_basis": (
                "C03 and C04 source inspection plus P008 measured profiles and "
                "tracemalloc results. P008 did not prove a specific cause; C05 "
                "removes source-visible setup candidates and measures the complete path."
            ),
        },
        "benchmarks": dict(benchmarks),
        "input_set_metadata": input_set_metadata(input_sets),
        "profiling": dict(profiles),
        "memory": dict(memory),
        "environment": environment_metadata(),
        "methodology": {
            "seed": P008_SEED,
            "warmups_per_candidate": DEFAULT_WARMUPS,
            "repetitions_per_candidate": DEFAULT_REPETITIONS,
            "order": (
                "Each block of six repetitions contains all six candidate "
                "permutations once; blocks are deterministically shuffled."
            ),
            "timing_wrapper": (
                "All candidates use the same _timed_batch function and a pre-bound "
                "evaluator. Candidate dispatch, input construction, stage checks, "
                "and checksum calculation occur outside the timer."
            ),
            "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
            "profiling_inputs": 256,
            "memory_samples_per_candidate": 64,
            "profiling_overhead_in_primary_timing": False,
        },
        "reproducibility": {
            "experiment_command": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m "
                "invsqrt_opt.fastpath_candidate"
            ),
            "focused_test_command": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q "
                "-p no:cacheprovider tests/test_fastpath_candidate.py"
            ),
            "regression_test_command": (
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
                "tests/test_candidate_performance_analysis.py "
                "tests/test_fastpath_candidate.py"
            ),
        },
        "source_sha256": dict(source_hashes),
        "input_artifact_sha256": dict(input_hashes),
        "limitations": [
            "Performance measurements are local classical Python microbenchmarks.",
            "cProfile and tracemalloc have instrumentation limitations.",
            "Exhaustive computational validation is not a formal proof.",
            "No quantum resource or official verifier implication is established.",
        ],
    }


def validate_result(result: Mapping[str, Any]) -> None:
    if result.get("schema_version") != "1":
        raise ValueError("unsupported schema version")
    if result.get("candidate", {}).get("id") != C05_CANDIDATE_ID:
        raise ValueError("candidate identity mismatch")
    contract = result.get("contract", {})
    if contract.get("relative_precision_limit") != str(_PRECISION_LIMIT):
        raise ValueError("precision contract mismatch")
    input_metadata = result.get("input_set_metadata", {})
    if not input_metadata:
        raise ValueError("benchmark input-set digest metadata is missing")
    for metadata in input_metadata.values():
        if (
            metadata.get("count", 0) < 1
            or metadata.get("unique_count", 0) != metadata.get("count")
            or len(metadata.get("sha256", "")) != 64
        ):
            raise ValueError("benchmark input-set metadata is invalid")
    full = contract.get("full_domain_validation", {})
    if full.get("inputs_evaluated") != 3_133_452:
        raise ValueError("full-domain evidence count mismatch")
    if result.get("decision", {}).get("status") == "RETAIN C05_FASTPATH":
        if not full.get("pass"):
            raise ValueError("cannot retain C05 without full-domain correctness")
        for data in result["benchmarks"].values():
            low, high = data["paired_relative_latency_percent"][
                "C05_FASTPATH"
            ]["bootstrap_median_95_percent_interval"]
            if high >= -2 or low >= 0:
                raise ValueError("cannot retain C05 without measured benefit")


def _run_experiment() -> dict[str, Any]:
    source_hashes, input_hashes = verify_p008_preflight()
    del source_hashes, input_hashes
    input_sets = build_input_sets(seed=P008_SEED, large_size=LARGE_SET_SIZE)
    boundary_and_random = tuple(
        sorted(
            set(input_sets["stratified_random_4096"])
            | set(input_sets["p002_historical_387"])
        )
    )
    representative = validate_representative_inputs(boundary_and_random)
    full_validation = validate_full_domain()
    benchmarks = {
        name: benchmark_input_set(
            values,
            repetitions=DEFAULT_REPETITIONS,
            warmups=DEFAULT_WARMUPS,
            seed=P008_SEED + index,
        )
        for index, (name, values) in enumerate(input_sets.items())
    }
    profile_values = input_sets["p002_historical_387"][:256]
    profiles = profile_candidates(profile_values)
    evaluators = _candidate_evaluators()
    memory = {
        name: measure_memory(evaluators[name], profile_values[:64])
        for name in evaluators
    }
    source_hashes = _source_hashes()
    input_hashes = _input_hashes()
    return build_result(
        input_sets=input_sets,
        representative_validation=representative,
        full_validation=full_validation,
        benchmarks=benchmarks,
        profiles=profiles,
        memory=memory,
        source_hashes=source_hashes,
        input_hashes=input_hashes,
    )


def render_report(result: Mapping[str, Any]) -> str:
    lines = [
        "# INVSQRT-009 — Low-Overhead Fast-Path Candidate",
        "",
        f"**Decision: {result['decision']['status']}.**",
        "",
        "## Preflight",
        "",
        "- Repository: `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI`.",
        "- Branch: `feat/invsqrt-optimization`.",
        "- HEAD: `44f81ae566c71b5353ef98dcd0a0a31dd4613d55`.",
        "- Upstream: `origin/feat/invsqrt-optimization`, 0 ahead / 0 behind.",
        "- Required P008 deliverable digests and P007/earlier source and artifact digests verified before edits.",
        "- At preflight, staged and tracked-modified paths were empty; existing untracked paths were preserved.",
        "",
        "## Source-path hot spots and C05 design",
        "",
        "P008's supported observations were: C04 made 1,280 fewer total profiled "
        "calls over 256 inputs but had +698 bytes median traced peak memory, while "
        "the bit-extraction-only timing interval crossed zero. These observations "
        "did not establish a single cause for C04's end-to-end slowdown.",
        "",
        "| Scope | C03 | C04_OPS | C05_FASTPATH |",
        "|---|---|---|---|",
        "| Per input setup | Candidate type/ID checks; builds selected-width dict and checks; fixed precision constant | Linear candidate lookup; constructs precision and width/index dictionaries | No candidate lookup; reuses immutable precision; fixed module-level widths; uses lists instead of width/y-bit maps |",
        "| Bit reads | Calls `_bit` at selector/delta/product rows and y-bit mapping | Builds 22-bit tuple and indexes it; direct y-bit mapping | Direct shifts/masks at C03 sites; no 22-bit cache |",
        "| Arithmetic | Checked helpers, row-truncated products, bounded accumulators | Same semantics | Same checked helpers/order, truncation and register widths |",
        "| Per-input objects | Lists, mappings, row tuples, result dataclass | More mappings and bit tuple | Keeps required arithmetic row/result objects; removes avoidable setup mappings |",
        "",
        "C05 is an isolated evaluator. It does not replace C03 or modify C01–C04. "
        "There is no global mutable state. Input/domain checks and checked storage, "
        "subtraction, and product helpers remain in the path.",
        "",
        "Measured P008 profile evidence and source observations motivate the "
        "optimization, but do not by themselves prove which setup costs dominate.",
        "",
        "## Correctness",
        "",
        f"- Representative inputs checked: {result['contract']['representative_validation']['input_count']}; C04/C05 stage mismatch count: {result['contract']['representative_validation']['stage_mismatch_count']}; pass: {result['contract']['representative_validation']['pass']}.",
        f"- Exhaustive domain: {result['contract']['full_domain_validation']['minimum_inclusive']}..{result['contract']['full_domain_validation']['maximum_inclusive']}; inputs evaluated: {result['contract']['full_domain_validation']['inputs_evaluated']:,}/{result['contract']['full_domain_validation']['expected_input_count']:,}.",
        f"- Arithmetic failures: {result['contract']['full_domain_validation']['arithmetic_failure_count']}; intermediate mismatches: {result['contract']['full_domain_validation']['intermediate_stage_mismatch_count']}; output mismatches: {result['contract']['full_domain_validation']['output_mismatch_count']}; repeated execution mismatches: {result['contract']['full_domain_validation']['repeated_execution_mismatch_count']}.",
        f"- Precision violations: {result['contract']['full_domain_validation']['precision_violation_count']}; max relative error `{result['contract']['full_domain_validation']['maximum_relative_phase_error']}` at input `{result['contract']['full_domain_validation']['maximum_relative_error_input']}`; threshold `{result['contract']['relative_precision_limit']}`.",
        f"- Full-domain correctness pass: **{result['contract']['full_domain_validation']['pass']}**.",
        "",
        "## Controlled benchmark",
        "",
        f"- Python: `{result['environment']['python_version']}` ({result['environment']['implementation']}); platform `{result['environment']['platform']}`; CPU `{result['environment']['cpu_model'] or result['environment']['processor']}`.",
        f"- Process configuration: {result['environment']['logical_cpu_count']} logical CPUs; affinity `{result['environment']['process_cpu_affinity']}`; GC enabled `{result['environment']['garbage_collection_enabled']}`; `PYTHONHASHSEED={result['environment']['python_hash_seed']}`.",
        f"- Seed: {result['methodology']['seed']}; 3 warm-ups and 30 measured repetitions per candidate; same evaluator wrapper; balanced, deterministically shuffled candidate orders.",
        "- P002 historical 387 corpus and P008-derived 4,096-input stratified corpus are both included.",
        "- Pre-timing stage equality and per-repetition output checksums are required. Dispatch, input building, oracle checks, and checksum sums are outside the timed window.",
        "",
        "Input set SHA-256 digests (concatenated unsigned 32-bit big-endian input integers):",
        "",
        "| Input set | Count | Unique | Min | Max | SHA-256 |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for name, metadata in result["input_set_metadata"].items():
        lines.append(
            f"| `{name}` | {metadata['count']} | {metadata['unique_count']} | "
            f"{metadata['minimum']} | {metadata['maximum']} | "
            f"`{metadata['sha256']}` |"
        )
    lines.extend(
        [
            "",
        "| Input set | Candidate | Median s | Mean s | Std dev s | Min s | Max s | IQR s | Median µs/input |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for set_name, data in result["benchmarks"].items():
        for candidate in ("C03", "C04_OPS", "C05_FASTPATH"):
            stats = data["statistics_seconds"][candidate]
            per_input = data["statistics_seconds_per_input"][candidate]
            lines.append(
                f"| `{set_name}` | {candidate} | {stats['median']:.6f} | "
                f"{stats['mean']:.6f} | {stats['sample_standard_deviation']:.6f} | "
                f"{stats['minimum']:.6f} | {stats['maximum']:.6f} | "
                f"{stats['interquartile_range']:.6f} | "
                f"{per_input['median'] * 1e6:.3f} |"
            )
        lines.append("")
        for candidate in ("C04_OPS", "C05_FASTPATH"):
            paired = data["paired_relative_latency_percent"][candidate]
            low, high = paired["bootstrap_median_95_percent_interval"]
            lines.append(
                f"- {set_name}, {candidate} vs C03: paired median "
                f"{paired['median_percent']:+.3f}%, mean "
                f"{paired['mean_percent']:+.3f}%, 95% bootstrap interval "
                f"[{low:+.3f}%, {high:+.3f}%]."
            )
        lines.append("")
    lines.extend(
        [
            "## Profiling and memory",
            "",
            "| Candidate | Calls over profiled set | Candidate lookup calls | `_bit` calls | Median traced peak bytes |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for candidate in ("C03", "C04_OPS", "C05_FASTPATH"):
        profile = result["profiling"][candidate]
        candidate_lookups = sum(
            count
            for label, count in profile["function_call_counts"].items()
            if label.endswith(":candidate_by_id")
        )
        bit_calls = sum(
            count
            for label, count in profile["function_call_counts"].items()
            if label.endswith(":_bit")
        )
        peak = result["memory"][candidate]["peak_bytes"]["median"]
        lines.append(
            f"| {candidate} | {profile['total_calls']} | {candidate_lookups} | "
            f"{bit_calls} | {peak:.0f} |"
        )
    lines.extend(
        [
            "",
            "cProfile counts/timings include profiler overhead and are not used in "
            "the primary benchmark. tracemalloc measures Python allocations for "
            "one call after collection, not process RSS. These observations are "
            "descriptive; none alone establishes causal latency attribution.",
            "",
            "## Decision and limitations",
            "",
            f"**{result['decision']['status']}.** {result['decision']['rationale']}",
            "",
            "C04 remains rejected for performance use per P008. No quantum gate, "
            "qubit, Toffoli/T, reversible depth, score, or verifier claim is made.",
            "",
            "## Reproduction",
            "",
            "```text",
            result["reproducibility"]["experiment_command"],
            result["reproducibility"]["focused_test_command"],
            result["reproducibility"]["regression_test_command"],
            "```",
            "",
            "Exhaustive validation is computational testing, not formal proof. "
            "The 4,096-input benchmark is a local microbenchmark and remains "
            "sensitive to host scheduling and runtime conditions.",
            "",
            "Next direction: keep C03 as the reference and repeat this isolated "
            "candidate comparison on a second controlled host before considering "
            "broader use; do not infer circuit-level savings from Python timings.",
            "",
            "## Source and input artifact SHA-256",
            "",
            "| Kind | Path | SHA-256 |",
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
    parser.add_argument("--render-existing", action="store_true")
    args = parser.parse_args()
    if args.render_existing:
        existing = json.loads(RESULT_PATH.read_text(encoding="utf-8"))
        existing["source_sha256"] = _source_hashes()
        existing["input_artifact_sha256"] = _input_hashes()
        existing["input_set_metadata"] = input_set_metadata(
            build_input_sets(seed=P008_SEED, large_size=LARGE_SET_SIZE)
        )
        validate_result(existing)
        _write_result(existing)
    else:
        result = _run_experiment()
        validate_result(result)
        _write_result(result)
    print(f"wrote {RESULT_PATH}")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
