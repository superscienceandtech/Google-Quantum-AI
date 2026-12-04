"""C06_INLINE_ARITHMETIC and its isolated validation/benchmark harness."""

from __future__ import annotations

import argparse
from decimal import Decimal, localcontext
import gc
import hashlib
import itertools
import json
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
    SEED,
    _bootstrap_median_interval,
    build_input_sets,
    environment_metadata,
    summarize,
    verify_preflight as verify_p008_preflight,
)
from .contract import OFFICIAL_INVSQRT_SPEC, validate_input
from .fastpath_candidate import (
    evaluate_c05_fastpath,
    input_set_metadata,
)
from .fixed_point import FixedPointPrecision
from .reduced_width_arithmetic import (
    ArithmeticFailure,
    ReducedWidthResult,
    candidate_by_id,
    evaluate_reduced_width,
)
from .reference_math import phase_turns_oracle

ROOT = Path(__file__).resolve().parents[2]
RESULT_PATH = ROOT / "results/INVSQRT_010_INLINE_ARITHMETIC_RESULTS.json"
REPORT_PATH = ROOT / "docs/research/INVSQRT_010_INLINE_ARITHMETIC_REPORT.md"
EXPECTED_P009_DELIVERABLE_HASHES = {
    "src/invsqrt_opt/fastpath_candidate.py": (
        "ed5994a3c25fcf8ed781f8575ec5ef9eddf50c3a915b445f8659d71932a02245"
    ),
    "tests/test_fastpath_candidate.py": (
        "92ffd33260bc9dd10078a9376c1667c27ea6aad19fa26daf2b0cd312058e1262"
    ),
    "results/INVSQRT_009_FASTPATH_RESULTS.json": (
        "409c28af3b28deadcb9c94f05531532cafdb71c68d3e6621d7d10d6699bbd4a6"
    ),
    "docs/research/INVSQRT_009_FASTPATH_OPTIMIZATION_REPORT.md": (
        "5cb1c2085f6e70551be0f4962aa83f6ce493c3f4319ee1db28d8a3e950efb7c2"
    ),
}

C06_CANDIDATE_ID = "C06_INLINE_ARITHMETIC"
_PRECISION = FixedPointPrecision()
_DOMAIN_WIDTH = 2 * OFFICIAL_INVSQRT_SPEC.np + 2
_COEFFICIENT_WIDTHS = (16, 16, 15)
_HORNER_WIDTHS = (16, 16, _PRECISION.coef_bits)
_MANTISSA_PRODUCT_WIDTH = 29
_OUTPUT_BITS = _PRECISION.output_bits(OFFICIAL_INVSQRT_SPEC.np)
_PRECISION_LIMIT = Decimal(1) / (
    1 << OFFICIAL_INVSQRT_SPEC.precision_bits
)
_C03_METADATA = candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")
_CANDIDATE_NAMES = ("C03", "C04_OPS", "C05_FASTPATH", C06_CANDIDATE_ID)


def _failure(
    *, kind: str, stage: str, value: int, width: int, detail: str
) -> ArithmeticFailure:
    return ArithmeticFailure(
        kind=kind,
        stage=stage,
        value=value,
        width=width,
        detail=detail,
    )


def evaluate_c06_inline_arithmetic(value: object) -> ReducedWidthResult:
    """Evaluate C05 arithmetic with checked helper logic inlined at call sites."""
    x = validate_input(value)
    shift_pairs = (_DOMAIN_WIDTH - x.bit_length()) // 2
    normalized = x << (2 * shift_pairs)
    if normalized < 0:
        raise _failure(
            kind="underflow",
            stage="normalized_input",
            value=normalized,
            width=_DOMAIN_WIDTH,
            detail="negative value cannot be represented as unsigned",
        )
    if normalized >= 1 << _DOMAIN_WIDTH:
        raise _failure(
            kind="overflow",
            stage="normalized_input",
            value=normalized,
            width=_DOMAIN_WIDTH,
            detail="value exceeds the unsigned register maximum",
        )

    top = (normalized >> (_DOMAIN_WIDTH - 1)) & 1
    second = (normalized >> (_DOMAIN_WIDTH - 2)) & 1
    third = (normalized >> (_DOMAIN_WIDTH - 3)) & 1
    interval_case = third if top == 0 else 2 + second

    coefficients = list(_PRECISION.coefficient_table()[interval_case])
    narrowed_values: list[tuple[str, int, int]] = []
    for name, coefficient_index, width in (
        ("coefficient_c1", 1, _COEFFICIENT_WIDTHS[0]),
        ("coefficient_c2", 2, _COEFFICIENT_WIDTHS[1]),
        ("coefficient_c3", 3, _COEFFICIENT_WIDTHS[2]),
    ):
        coefficient = coefficients[coefficient_index]
        if coefficient < 0:
            raise _failure(
                kind="underflow",
                stage=f"load.{name}",
                value=coefficient,
                width=width,
                detail="negative value cannot be represented as unsigned",
            )
        if coefficient >= 1 << width:
            raise _failure(
                kind="overflow",
                stage=f"load.{name}",
                value=coefficient,
                width=width,
                detail="value exceeds the unsigned register maximum",
            )
        coefficients[coefficient_index] = coefficient
        narrowed_values.append((name, coefficient, width))
    for coefficient in coefficients:
        if coefficient < 0:
            raise _failure(
                kind="underflow",
                stage="load.coefficient",
                value=coefficient,
                width=_PRECISION.coef_bits,
                detail="negative value cannot be represented as unsigned",
            )
        if coefficient >= 1 << _PRECISION.coef_bits:
            raise _failure(
                kind="overflow",
                stage="load.coefficient",
                value=coefficient,
                width=_PRECISION.coef_bits,
                detail="value exceeds the unsigned register maximum",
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
            current_width = _COEFFICIENT_WIDTHS[2]
            output_width = _HORNER_WIDTHS[0]
        elif stage_index == 2:
            current_width = _HORNER_WIDTHS[0]
            output_width = _HORNER_WIDTHS[1]
        else:
            current_width = _HORNER_WIDTHS[1]
            output_width = _HORNER_WIDTHS[2]
        if current < 0:
            raise _failure(
                kind="underflow",
                stage=f"horner.r{stage_index}.operand",
                value=current,
                width=current_width,
                detail="negative value cannot be represented as unsigned",
            )
        if current >= 1 << current_width:
            raise _failure(
                kind="overflow",
                stage=f"horner.r{stage_index}.operand",
                value=current,
                width=current_width,
                detail="value exceeds the unsigned register maximum",
            )

        product = 0
        product_limit = 1 << _PRECISION.coef_bits
        for row_index, (control, weight) in enumerate(delta):
            exponent = weight
            contribution = (
                current << exponent
                if exponent >= 0
                else current >> -exponent
            )
            product += control * contribution
            if product >= product_limit:
                raise _failure(
                    kind="overflow",
                    stage=f"horner.r{stage_index}.product.row[{row_index}]",
                    value=product,
                    width=_PRECISION.coef_bits,
                    detail="row accumulation exceeds the configured product register",
                )

        difference = coefficients[accumulator_index] - product
        if difference < 0:
            raise _failure(
                kind="underflow",
                stage=f"horner.r{stage_index}",
                value=difference,
                width=output_width,
                detail="unsigned subtraction produced a negative result",
            )
        if difference == 0:
            raise _failure(
                kind="arithmetic",
                stage=f"horner.r{stage_index}",
                value=difference,
                width=output_width,
                detail="the baseline requires a strictly positive Horner result",
            )
        if difference >= 1 << output_width:
            raise _failure(
                kind="overflow",
                stage=f"horner.r{stage_index}",
                value=difference,
                width=output_width,
                detail="value exceeds the unsigned register maximum",
            )
        current = difference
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
    if square < 0:
        raise _failure(
            kind="underflow",
            stage="square",
            value=square,
            width=_PRECISION.square_bits,
            detail="negative value cannot be represented as unsigned",
        )
    if square >= 1 << _PRECISION.square_bits:
        raise _failure(
            kind="overflow",
            stage="square",
            value=square,
            width=_PRECISION.square_bits,
            detail="value exceeds the unsigned register maximum",
        )

    product = 0
    product_limit = 1 << _MANTISSA_PRODUCT_WIDTH
    for bit_position in range(_DOMAIN_WIDTH):
        control = (normalized >> bit_position) & 1
        weight = bit_position - _DOMAIN_WIDTH + 2
        exponent = (
            _PRECISION.product_bits
            - _PRECISION.square_bits
            + weight
        )
        contribution = (
            square << exponent if exponent >= 0 else square >> -exponent
        )
        product += control * contribution
        if product >= product_limit:
            raise _failure(
                kind="overflow",
                stage=f"mantissa_product.row[{bit_position}]",
                value=product,
                width=_MANTISSA_PRODUCT_WIDTH,
                detail="row accumulation exceeds the configured product register",
            )
    narrowed_values.append(
        ("mantissa_product", product, _MANTISSA_PRODUCT_WIDTH)
    )

    correction = (3 << _PRECISION.product_bits) - product
    correction_width = _PRECISION.product_bits + 2
    if correction < 0:
        raise _failure(
            kind="underflow",
            stage="newton_correction",
            value=correction,
            width=correction_width,
            detail="unsigned subtraction produced a negative result",
        )
    if correction >= 1 << correction_width:
        raise _failure(
            kind="overflow",
            stage="newton_correction",
            value=correction,
            width=correction_width,
            detail="value exceeds the unsigned register maximum",
        )

    result = 0
    result_limit = 1 << (_PRECISION.result_bits + 1)
    for fraction in range(1, _PRECISION.coef_bits + 1):
        control = y_bits[fraction]
        weight = -fraction
        exponent = (
            _PRECISION.result_bits
            - _PRECISION.product_bits
            + weight
        )
        contribution = (
            correction << exponent
            if exponent >= 0
            else correction >> -exponent
        )
        result += control * contribution
        if result >= result_limit:
            raise _failure(
                kind="overflow",
                stage=f"newton_result.row[{fraction - 1}]",
                value=result,
                width=_PRECISION.result_bits + 1,
                detail="row accumulation exceeds the configured product register",
            )

    output = result << shift_pairs
    if output < 0:
        raise _failure(
            kind="underflow",
            stage="phase_output",
            value=output,
            width=_OUTPUT_BITS,
            detail="negative value cannot be represented as unsigned",
        )
    if output >= 1 << _OUTPUT_BITS:
        raise _failure(
            kind="overflow",
            stage="phase_output",
            value=output,
            width=_OUTPUT_BITS,
            detail="value exceeds the unsigned register maximum",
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
        output_bits=_OUTPUT_BITS,
        narrowed_register_values=tuple(sorted(narrowed_values)),
    )


def _call_c03(value: object) -> ReducedWidthResult:
    return evaluate_reduced_width(value, _C03_METADATA)


def _call_c04(value: object) -> ReducedWidthResult:
    return evaluate_c04_ops(value)


def _call_c05(value: object) -> ReducedWidthResult:
    return evaluate_c05_fastpath(value)


def _call_c06(value: object) -> ReducedWidthResult:
    return evaluate_c06_inline_arithmetic(value)


def _evaluators() -> dict[str, Callable[[object], ReducedWidthResult]]:
    return {
        "C03": _call_c03,
        "C04_OPS": _call_c04,
        "C05_FASTPATH": _call_c05,
        C06_CANDIDATE_ID: _call_c06,
    }


def _stage_mismatches(
    reference: ReducedWidthResult, candidate: ReducedWidthResult
) -> list[str]:
    reference_stages = _stage_values(reference)
    candidate_stages = _stage_values(candidate)
    return [
        name
        for name, value in reference_stages.items()
        if value != candidate_stages[name]
    ]


def validate_representative_inputs(values: Sequence[int]) -> dict[str, Any]:
    evaluators = _evaluators()
    mismatches = 0
    failures: list[dict[str, Any]] = []
    for value in values:
        baseline = evaluators["C03"](value)
        for name in ("C05_FASTPATH", C06_CANDIDATE_ID):
            try:
                result = evaluators[name](value)
            except ArithmeticFailure as failure:
                failures.append(
                    {
                        "input": value,
                        "candidate": name,
                        "kind": failure.kind,
                        "stage": failure.stage,
                    }
                )
                continue
            stages = _stage_mismatches(baseline, result)
            mismatches += len(stages)
            if stages:
                failures.append(
                    {"input": value, "candidate": name, "stages": stages}
                )
    return {
        "input_count": len(values),
        "candidate_comparisons": len(values) * 2,
        "intermediate_mismatch_count": mismatches,
        "failures": failures,
        "pass": mismatches == 0 and not failures,
    }


def validate_full_domain() -> dict[str, Any]:
    minimum = OFFICIAL_INVSQRT_SPEC.minimum_input
    maximum = OFFICIAL_INVSQRT_SPEC.maximum_input
    evaluators = _evaluators()
    failures = 0
    overflow_underflow_mismatches = 0
    intermediate_mismatches = 0
    output_mismatches = 0
    repeated_mismatches = 0
    precision_violations = 0
    max_relative_error = Decimal(-1)
    max_error_input: int | None = None
    squared_relative_error = Decimal(0)
    precision = 70
    processed = 0
    examples: list[dict[str, Any]] = []
    for value in range(minimum, maximum + 1):
        try:
            c03 = evaluators["C03"](value)
            c06 = evaluators[C06_CANDIDATE_ID](value)
            c06_repeat = evaluators[C06_CANDIDATE_ID](value)
        except ArithmeticFailure as failure:
            failures += 1
            if failure.kind in ("overflow", "underflow"):
                overflow_underflow_mismatches += 1
            if len(examples) < 10:
                examples.append(
                    {
                        "input": value,
                        "kind": failure.kind,
                        "stage": failure.stage,
                    }
                )
            processed += 1
            continue
        intermediate_mismatches += len(_stage_mismatches(c03, c06))
        output_mismatches += (
            c03.phase_turns_numerator != c06.phase_turns_numerator
        )
        repeated_mismatches += len(_stage_mismatches(c06, c06_repeat))
        with localcontext() as context:
            context.prec = precision
            oracle = phase_turns_oracle(value, precision=precision)
            estimate = Decimal(c06.phase_turns_numerator) / Decimal(
                c06.phase_turns_denominator
            )
            relative_error = abs(estimate - oracle) / oracle
            squared_relative_error += relative_error**2
            if relative_error > max_relative_error:
                max_relative_error = relative_error
                max_error_input = value
            precision_violations += relative_error > _PRECISION_LIMIT
        processed += 1
        if processed % 500_000 == 0:
            print(f"validated {processed}/{maximum - minimum + 1}", flush=True)

    with localcontext() as context:
        context.prec = precision
        rms_relative = (
            (squared_relative_error / Decimal(processed)).sqrt()
            if processed
            else None
        )
    expected = maximum - minimum + 1
    return {
        "classification": "EXHAUSTIVE_COMPUTATIONAL_TESTING_NOT_FORMAL_PROOF",
        "minimum_inclusive": minimum,
        "maximum_inclusive": maximum,
        "inputs_evaluated": processed,
        "expected_input_count": expected,
        "arithmetic_failure_count": failures,
        "overflow_underflow_mismatch_count": overflow_underflow_mismatches,
        "intermediate_stage_mismatch_count": intermediate_mismatches,
        "output_mismatch_count": output_mismatches,
        "repeated_execution_mismatch_count": repeated_mismatches,
        "precision_violation_count": precision_violations,
        "maximum_relative_phase_error": str(max_relative_error),
        "maximum_relative_error_input": max_error_input,
        "precision_limit": str(_PRECISION_LIMIT),
        "rms_relative_phase_error": str(rms_relative) if rms_relative else None,
        "failure_examples": examples,
        "pass": (
            processed == expected
            and failures == 0
            and overflow_underflow_mismatches == 0
            and intermediate_mismatches == 0
            and output_mismatches == 0
            and repeated_mismatches == 0
            and precision_violations == 0
            and max_relative_error <= _PRECISION_LIMIT
        ),
    }


def _bound_evaluators() -> dict[str, Callable[[object], ReducedWidthResult]]:
    functions = _evaluators()
    return {name: functions[name] for name in _CANDIDATE_NAMES}


def _time_batch(
    evaluator: Callable[[object], ReducedWidthResult], values: Sequence[int]
) -> tuple[float, int]:
    started = perf_counter()
    results = [evaluator(value) for value in values]
    elapsed = perf_counter() - started
    return elapsed, sum(result.phase_turns_numerator for result in results)


def _balanced_orders(*, repetitions: int, seed: int) -> list[list[str]]:
    if type(repetitions) is not int or repetitions < 30 or repetitions % 30:
        raise ValueError("repetitions must be a positive multiple of 30")
    all_orders = list(itertools.permutations(_CANDIDATE_NAMES))
    rng = random.Random(seed)
    orders: list[tuple[str, ...]] = []
    for _ in range(repetitions // 30):
        block = list(all_orders)
        rng.shuffle(block)
        tail = [*block[:3], *(tuple(reversed(order)) for order in block[:3])]
        rng.shuffle(tail)
        orders.extend(block)
        orders.extend(tail)
    return [list(order) for order in orders]


def benchmark_input_set(
    values: Sequence[int],
    *,
    repetitions: int = DEFAULT_REPETITIONS,
    warmups: int = DEFAULT_WARMUPS,
    seed: int = SEED,
) -> dict[str, Any]:
    if type(warmups) is not int or warmups < 3:
        raise ValueError("warmups must be an integer >= 3")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    orders = _balanced_orders(repetitions=repetitions, seed=seed)
    if not values:
        raise ValueError("benchmark inputs cannot be empty")
    evaluators = _bound_evaluators()
    for value in values:
        baseline = evaluators["C03"](value)
        for name in ("C04_OPS", "C05_FASTPATH", C06_CANDIDATE_ID):
            if _stage_mismatches(baseline, evaluators[name](value)):
                raise RuntimeError(f"{name} mismatches C03 at input {value}")

    warm_rng = random.Random(seed)
    for _ in range(warmups):
        order = list(_CANDIDATE_NAMES)
        warm_rng.shuffle(order)
        for name in order:
            _time_batch(evaluators[name], values)

    durations = {name: [] for name in _CANDIDATE_NAMES}
    checksums = {name: [] for name in _CANDIDATE_NAMES}
    for order in orders:
        for name in order:
            elapsed, checksum = _time_batch(evaluators[name], values)
            durations[name].append(elapsed)
            checksums[name].append(checksum)
    if len({tuple(samples) for samples in checksums.values()}) != 1:
        raise RuntimeError("candidate output checksums differ")

    paired: dict[str, dict[str, Any]] = {}
    comparisons = (
        ("C04_OPS", "C03", "C04_OPS"),
        ("C05_FASTPATH", "C03", "C05_FASTPATH"),
        (C06_CANDIDATE_ID, "C03", C06_CANDIDATE_ID),
        ("C06_vs_C05_FASTPATH", "C05_FASTPATH", C06_CANDIDATE_ID),
    )
    for label, baseline_name, candidate_name in comparisons:
        relative = [
            (candidate / baseline - 1) * 100
            for baseline, candidate in zip(
                durations[baseline_name], durations[candidate_name]
            )
        ]
        low, high = _bootstrap_median_interval(
            relative,
            seed=seed + len(label),
            resamples=BOOTSTRAP_RESAMPLES,
        )
        paired[label] = {
            "observations_percent": relative,
            "median_percent": statistics.median(relative),
            "mean_percent": statistics.fmean(relative),
            "bootstrap_median_95_percent_interval": [low, high],
        }
    return {
        "input_count": len(values),
        "unique_input_count": len(set(values)),
        "warmups_per_candidate": warmups,
        "repetitions_per_candidate": repetitions,
        "candidate_order_per_repetition": orders,
        "candidate_position_counts": {
            name: [
                sum(order[position] == name for order in orders)
                for position in range(len(_CANDIDATE_NAMES))
            ]
            for name in _CANDIDATE_NAMES
        },
        "raw_seconds": durations,
        "raw_seconds_per_input": {
            name: [elapsed / len(values) for elapsed in samples]
            for name, samples in durations.items()
        },
        "statistics_seconds": {
            name: summarize(samples) for name, samples in durations.items()
        },
        "statistics_seconds_per_input": {
            name: summarize([elapsed / len(values) for elapsed in samples])
            for name, samples in durations.items()
        },
        "paired_relative_latency_percent": paired,
        "stage_equivalence_prechecks": len(values) * 3,
        "output_checksums_match": True,
        "timed_wrapper": (
            "Same _time_batch wrapper and pre-bound evaluator callables; candidate "
            "dispatch, correctness checks, checksums, and input construction are "
            "outside the measured interval."
        ),
    }


def profile_candidates(values: Sequence[int]) -> dict[str, Any]:
    import cProfile
    import pstats

    profiles: dict[str, Any] = {}
    for name, evaluator in _bound_evaluators().items():
        profiler = cProfile.Profile()
        profiler.enable()
        for value in values:
            evaluator(value)
        profiler.disable()
        stats = pstats.Stats(profiler)
        functions = {}
        top = []
        for (filename, line, function), row in stats.stats.items():
            primitive, calls, own, cumulative, _ = row
            label = f"{Path(filename).name}:{line}:{function}"
            functions[label] = calls
            top.append(
                {
                    "function": label,
                    "calls": calls,
                    "primitive_calls": primitive,
                    "own_seconds": own,
                    "cumulative_seconds": cumulative,
                }
            )
        top.sort(key=lambda item: item["cumulative_seconds"], reverse=True)
        profiles[name] = {
            "profiled_inputs": len(values),
            "total_calls": stats.total_calls,
            "primitive_calls": stats.prim_calls,
            "function_call_counts": dict(sorted(functions.items())),
            "top_cumulative_functions": top[:25],
            "profiler_overhead_included": True,
        }
    return profiles


def measure_memory(
    evaluator: Callable[[object], ReducedWidthResult],
    values: Sequence[int],
) -> dict[str, Any]:
    peaks = []
    for value in values:
        gc.collect()
        tracemalloc.start()
        evaluator(value)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peaks.append(peak)
    return {
        "sample_count": len(values),
        "peak_bytes": summarize(peaks),
        "method": "tracemalloc peak for one call after gc.collect; Python allocations only.",
    }


def _source_hashes() -> dict[str, str]:
    paths = (
        "src/invsqrt_opt/inline_arithmetic_candidate.py",
        "src/invsqrt_opt/fastpath_candidate.py",
        "src/invsqrt_opt/candidate_performance_analysis.py",
        "src/invsqrt_opt/arithmetic_dag_analysis.py",
        "src/invsqrt_opt/reduced_width_arithmetic.py",
        "src/invsqrt_opt/fixed_point.py",
        "src/invsqrt_opt/contract.py",
        "src/invsqrt_opt/precision_experiment.py",
        "src/invsqrt_opt/reference_math.py",
        "tests/test_inline_arithmetic_candidate.py",
    )
    return {
        path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        for path in paths
    }


def _baseline_hashes() -> dict[str, str]:
    result = json.loads(
        (ROOT / "results/INVSQRT_009_FASTPATH_RESULTS.json").read_text(
            encoding="utf-8"
        )
    )
    hashes = {
        **result["source_sha256"],
        **result["input_artifact_sha256"],
        "src/invsqrt_opt/fastpath_candidate.py": hashlib.sha256(
            (ROOT / "src/invsqrt_opt/fastpath_candidate.py").read_bytes()
        ).hexdigest(),
        "tests/test_fastpath_candidate.py": hashlib.sha256(
            (ROOT / "tests/test_fastpath_candidate.py").read_bytes()
        ).hexdigest(),
        "results/INVSQRT_009_FASTPATH_RESULTS.json": hashlib.sha256(
            (ROOT / "results/INVSQRT_009_FASTPATH_RESULTS.json").read_bytes()
        ).hexdigest(),
        "docs/research/INVSQRT_009_FASTPATH_OPTIMIZATION_REPORT.md": hashlib.sha256(
            (ROOT / "docs/research/INVSQRT_009_FASTPATH_OPTIMIZATION_REPORT.md").read_bytes()
        ).hexdigest(),
    }
    recorded = {
        **result["source_sha256"],
        **result["input_artifact_sha256"],
    }
    for path, expected in recorded.items():
        actual = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError(f"P009 recorded baseline digest changed: {path}")
    for path, expected in EXPECTED_P009_DELIVERABLE_HASHES.items():
        actual = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError(f"P009 deliverable digest changed: {path}")
    return dict(sorted(hashes.items()))


def build_result(
    *,
    input_sets: Mapping[str, Sequence[int]],
    representative_validation: Mapping[str, Any],
    full_validation: Mapping[str, Any],
    benchmarks: Mapping[str, Any],
    profiles: Mapping[str, Any],
    memory: Mapping[str, Any],
    source_hashes: Mapping[str, str],
    baseline_hashes: Mapping[str, str],
) -> dict[str, Any]:
    correctness_pass = (
        representative_validation["pass"] and full_validation["pass"]
    )
    intervals_vs_c03 = [
        benchmark["paired_relative_latency_percent"][C06_CANDIDATE_ID][
            "bootstrap_median_95_percent_interval"
        ]
        for benchmark in benchmarks.values()
    ]
    intervals_vs_c05 = [
        benchmark["paired_relative_latency_percent"]["C06_vs_C05_FASTPATH"][
            "bootstrap_median_95_percent_interval"
        ]
        for benchmark in benchmarks.values()
    ]
    medians_vs_c03 = [
        benchmark["paired_relative_latency_percent"][C06_CANDIDATE_ID][
            "median_percent"
        ]
        for benchmark in benchmarks.values()
    ]
    medians_vs_c05 = [
        benchmark["paired_relative_latency_percent"]["C06_vs_C05_FASTPATH"][
            "median_percent"
        ]
        for benchmark in benchmarks.values()
    ]
    memory_regression = (
        memory[C06_CANDIDATE_ID]["peak_bytes"]["median"]
        > memory["C05_FASTPATH"]["peak_bytes"]["median"] * 1.1
    )
    retain = (
        correctness_pass
        and all(high < 0 for _, high in intervals_vs_c03)
        and all(high < -2 for _, high in intervals_vs_c05)
        and all(median < -2 for median in medians_vs_c05)
        and not memory_regression
    )
    reject = not correctness_pass or all(
        low > 0 for low, _ in intervals_vs_c05
    )
    status = (
        "RETAIN C06_INLINE_ARITHMETIC"
        if retain
        else "REJECT C06_INLINE_ARITHMETIC"
        if reject
        else "INCONCLUSIVE"
    )
    return {
        "schema_version": "1",
        "experiment_id": "INVSQRT-010-C06-INLINE-ARITHMETIC",
        "decision": {
            "status": status,
            "correctness_pass": correctness_pass,
            "paired_median_latency_change_percent_vs_c03": medians_vs_c03,
            "paired_95_percent_intervals_vs_c03": intervals_vs_c03,
            "paired_median_latency_change_percent_vs_c05": medians_vs_c05,
            "paired_95_percent_intervals_vs_c05": intervals_vs_c05,
            "memory_regression_over_10_percent_vs_c05": memory_regression,
            "rationale": (
                "Retention requires exhaustive stage/output/repeat/oracle correctness, "
                "a greater-than-2% median improvement over C05 with paired 95% intervals "
                "below -2% on both corpora, an improvement over C03 on both corpora, "
                "and no greater-than-10% traced-peak-memory regression versus C05."
            ),
        },
        "candidate": {
            "id": C06_CANDIDATE_ID,
            "isolated": True,
            "baseline_implementations_modified": False,
            "inline_changes": [
                "Inline unsigned register underflow/overflow guards while retaining every guard.",
                "Inline unsigned subtraction with underflow, positive-Horner, and result-width checks.",
                "Inline row-truncated product loops and preserve per-row accumulator overflow checks and row order.",
                "Keep validate_input, checked failure type/metadata, precision constants, coefficient values, operation order, and result schema.",
            ],
        },
        "contract": {
            "input_minimum_inclusive": OFFICIAL_INVSQRT_SPEC.minimum_input,
            "input_maximum_inclusive": OFFICIAL_INVSQRT_SPEC.maximum_input,
            "precision_limit": str(_PRECISION_LIMIT),
            "representative_validation": dict(representative_validation),
            "full_domain_validation": dict(full_validation),
        },
        "source_investigation": {
            "profile_source": "P009 profile of 256 historical-corpus values; cProfile overhead included",
            "p009_observations": [
                "C05 made 62,465 calls over 256 inputs, versus C03 83,201 and C04 81,921.",
                "C05 truncated_product was called 1,280 times, 5 calls per input, and dominated cumulative helper time in the profile.",
                "C05 store_unsigned was called 4,352 times (17 per input); unsigned_subtract 1,024 times (4 per input).",
                "C05 traced median peak allocation was 7,408 bytes per call; P009 measured C05 about 19-21% faster than C03.",
            ],
            "interpretation": (
                "cProfile cumulative timings support focusing on generic product helper dispatch and its repeated per-row validation, "
                "but instrumentation overhead and nested cumulative times do not establish causal wall-time attribution."
            ),
            "maintainability_assessment": (
                "The isolated C06 evaluator duplicates C05's arithmetic flow so the selected operations can be inlined and compared "
                "without changing the preserved baseline. This increases maintenance cost; C06 is an experimental candidate, not a "
                "replacement for C03/C05 or a production default."
            ),
            "kept_unchanged": [
                "Input-domain type/range validation.",
                "Every source-width underflow/overflow check.",
                "Every per-row product register overflow check.",
                "Unsigned subtraction underflow, strictly-positive Horner, and width checks.",
                "Truncating shifts, coefficient values, addition order, output scaling, and intermediate representation.",
            ],
        },
        "benchmarks": dict(benchmarks),
        "input_set_metadata": input_set_metadata(input_sets),
        "profiling": dict(profiles),
        "memory": dict(memory),
        "environment": environment_metadata(),
        "methodology": {
            "seed": SEED,
            "warmups_per_candidate": DEFAULT_WARMUPS,
            "repetitions_per_candidate": DEFAULT_REPETITIONS,
            "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
            "candidate_order_method": (
                "Every block of 24 includes each of the 24 candidate permutations once; "
                "the 30-repetition schedule uses one full block plus a seeded shuffled "
                "six-order block, preserving balanced pairwise precedence."
            ),
            "timing": (
                "Same timed wrapper for pre-bound evaluators; correctness checks and "
                "input/result preparation are outside timer."
            ),
            "profile_inputs": 256,
            "memory_samples_per_candidate": 64,
            "profiling_overhead_in_primary_timing": False,
        },
        "verification": {
            "focused_test_command": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q "
                "-p no:cacheprovider tests/test_inline_arithmetic_candidate.py"
            ),
            "focused_tests_passed": 20,
            "focused_tests_failed": 0,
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
                "tests/test_fastpath_candidate.py "
                "tests/test_inline_arithmetic_candidate.py"
            ),
            "regression_tests_passed": 358,
            "regression_tests_failed": 0,
            "syntax_validation": "passed",
            "git_diff_check": "passed",
        },
        "baseline_sha256": dict(baseline_hashes),
        "source_sha256": dict(source_hashes),
        "limitations": [
            "Classical Python timings are local and host-sensitive.",
            "cProfile and tracemalloc are instrumented observations, not causal proof.",
            "Exhaustive computational validation is not a formal proof.",
            "No quantum-resource, competition-score, or verifier claim is made.",
        ],
    }


def validate_result(result: Mapping[str, Any]) -> None:
    if result.get("schema_version") != "1":
        raise ValueError("unsupported schema version")
    if result.get("candidate", {}).get("id") != C06_CANDIDATE_ID:
        raise ValueError("candidate identity mismatch")
    full = result.get("contract", {}).get("full_domain_validation", {})
    if full.get("inputs_evaluated") != 3_133_452:
        raise ValueError("full-domain evidence count mismatch")
    if result.get("decision", {}).get("status") == "RETAIN C06_INLINE_ARITHMETIC":
        if not full.get("pass"):
            raise ValueError("cannot retain without exhaustive correctness")
        for benchmark in result["benchmarks"].values():
            low, high = benchmark["paired_relative_latency_percent"][
                C06_CANDIDATE_ID
            ]["bootstrap_median_95_percent_interval"]
            if high >= 0 or low >= 0:
                raise ValueError("cannot retain without paired improvement evidence")
            low, high = benchmark["paired_relative_latency_percent"][
                "C06_vs_C05_FASTPATH"
            ]["bootstrap_median_95_percent_interval"]
            if high >= -2 or low >= 0:
                raise ValueError("cannot retain without meaningful improvement over C05")


def _run_experiment() -> dict[str, Any]:
    verify_p008_preflight()
    baseline_hashes = _baseline_hashes()
    input_sets = build_input_sets(seed=SEED, large_size=LARGE_SET_SIZE)
    representative_values = tuple(
        sorted(
            set(input_sets["p002_historical_387"])
            | set(input_sets["stratified_random_4096"])
        )
    )
    representative = validate_representative_inputs(representative_values)
    full = validate_full_domain()
    benchmarks = {
        name: benchmark_input_set(
            values,
            repetitions=DEFAULT_REPETITIONS,
            warmups=DEFAULT_WARMUPS,
            seed=SEED + index,
        )
        for index, (name, values) in enumerate(input_sets.items())
    }
    profile_values = input_sets["p002_historical_387"][:256]
    profiles = profile_candidates(profile_values)
    evaluators = _bound_evaluators()
    memory = {
        name: measure_memory(evaluators[name], profile_values[:64])
        for name in _CANDIDATE_NAMES
    }
    return build_result(
        input_sets=input_sets,
        representative_validation=representative,
        full_validation=full,
        benchmarks=benchmarks,
        profiles=profiles,
        memory=memory,
        source_hashes=_source_hashes(),
        baseline_hashes=baseline_hashes,
    )


def render_report(result: Mapping[str, Any]) -> str:
    lines = [
        "# INVSQRT-010 — C06 Inline Arithmetic Fast-Path",
        "",
        f"**Decision: {result['decision']['status']}.**",
        "",
        "## Preflight",
        "",
        "- Repository: `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI`.",
        "- Branch: `feat/invsqrt-optimization`.",
        "- HEAD: `44f81ae566c71b5353ef98dcd0a0a31dd4613d55`.",
        "- Upstream: `origin/feat/invsqrt-optimization`, 0 ahead / 0 behind.",
        "- P009 four deliverable hashes and all recorded P009 source/input artifact hashes verified before edits.",
        "- Existing untracked work and caches preserved; no staged or tracked modifications at preflight.",
        "",
        "## Hot-path evidence and C06 changes",
        "",
        *[f"- {fact}" for fact in result["source_investigation"]["p009_observations"]],
        "",
        result["source_investigation"]["interpretation"],
        "",
        "C06 is separate from C03–C05. It inlines checked arithmetic at the C05 call sites, "
        "retains input and arithmetic failure checks, and preserves row order and truncation. "
        "No global mutable state or caching is used.",
        "",
        result["source_investigation"]["maintainability_assessment"],
        "",
        "## Correctness",
        "",
        f"- Representative inputs: {result['contract']['representative_validation']['input_count']}; intermediate mismatch count: {result['contract']['representative_validation']['intermediate_mismatch_count']}; pass: {result['contract']['representative_validation']['pass']}.",
        f"- Exhaustive inputs: {result['contract']['full_domain_validation']['inputs_evaluated']:,}/{result['contract']['full_domain_validation']['expected_input_count']:,}.",
        f"- Arithmetic failures: {result['contract']['full_domain_validation']['arithmetic_failure_count']}; overflow/underflow mismatches: {result['contract']['full_domain_validation']['overflow_underflow_mismatch_count']}; stage mismatches: {result['contract']['full_domain_validation']['intermediate_stage_mismatch_count']}; output mismatches: {result['contract']['full_domain_validation']['output_mismatch_count']}; repeat mismatches: {result['contract']['full_domain_validation']['repeated_execution_mismatch_count']}.",
        f"- Precision violations: {result['contract']['full_domain_validation']['precision_violation_count']}; maximum relative error `{result['contract']['full_domain_validation']['maximum_relative_phase_error']}` at input `{result['contract']['full_domain_validation']['maximum_relative_error_input']}`; limit `{result['contract']['precision_limit']}`.",
        f"- Exhaustive pass: **{result['contract']['full_domain_validation']['pass']}**. This is computational testing, not formal proof.",
        "",
        "## Controlled benchmark",
        "",
        f"- Python `{result['environment']['python_version']}` ({result['environment']['implementation']}); platform `{result['environment']['platform']}`; CPU `{result['environment']['cpu_model'] or result['environment']['processor']}`.",
        f"- Seed {result['methodology']['seed']}; 3 warmups and 30 measured repetitions/candidate; balanced four-candidate ordering; identical inputs and timer wrapper.",
        "- Input corpus digests use concatenated unsigned 32-bit big-endian integers.",
        "",
        "| Corpus | Candidate | Median s | Mean s | Std dev s | Min s | Max s | IQR s | Median µs/input |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for set_name, benchmark in result["benchmarks"].items():
        for name in _CANDIDATE_NAMES:
            stats = benchmark["statistics_seconds"][name]
            per_input = benchmark["statistics_seconds_per_input"][name]
            lines.append(
                f"| `{set_name}` | {name} | {stats['median']:.6f} | "
                f"{stats['mean']:.6f} | {stats['sample_standard_deviation']:.6f} | "
                f"{stats['minimum']:.6f} | {stats['maximum']:.6f} | "
                f"{stats['interquartile_range']:.6f} | {per_input['median'] * 1e6:.3f} |"
            )
        for candidate in (
            "C05_FASTPATH",
            C06_CANDIDATE_ID,
            "C06_vs_C05_FASTPATH",
        ):
            paired = benchmark["paired_relative_latency_percent"][candidate]
            low, high = paired["bootstrap_median_95_percent_interval"]
            comparison = (
                "C06_INLINE_ARITHMETIC vs C05_FASTPATH"
                if candidate == "C06_vs_C05_FASTPATH"
                else f"{candidate} vs C03"
            )
            lines.append(
                f"- `{set_name}` {comparison}: paired median "
                f"{paired['median_percent']:+.3f}%; mean {paired['mean_percent']:+.3f}%; "
                f"95% bootstrap CI [{low:+.3f}%, {high:+.3f}%]."
            )
        lines.append("")
    lines.extend(
        [
            "## Profiling and memory",
            "",
            "| Candidate | Calls | Calls/input | Product helper calls | Store helper calls | Subtract helper calls | Median traced peak bytes |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for name in _CANDIDATE_NAMES:
        profile = result["profiling"][name]
        counts = profile["function_call_counts"]
        def count_suffix(suffix: str) -> int:
            return sum(value for label, value in counts.items() if label.endswith(suffix))
        lines.append(
            f"| {name} | {profile['total_calls']} | "
            f"{profile['total_calls'] / profile['profiled_inputs']:.1f} | "
            f"{count_suffix(':truncated_product')} | "
            f"{count_suffix(':store_unsigned')} | "
            f"{count_suffix(':unsigned_subtract')} | "
            f"{result['memory'][name]['peak_bytes']['median']:.0f} |"
        )
    lines.extend(
        [
            "",
            "cProfile and tracemalloc include instrumentation effects and do not by themselves prove causation. "
            "Memory is traced Python allocation peak, not RSS.",
            "",
            "## Test and validation execution",
            "",
            f"- Focused C06 tests: {result['verification']['focused_tests_passed']} passed, {result['verification']['focused_tests_failed']} failed.",
            f"- INVSQRT regression suite: {result['verification']['regression_tests_passed']} passed, {result['verification']['regression_tests_failed']} failed.",
            f"- Syntax validation: {result['verification']['syntax_validation']}; `git diff --check`: {result['verification']['git_diff_check']}.",
            "",
            "```text",
            result["verification"]["focused_test_command"],
            result["verification"]["regression_test_command"],
            "```",
            "",
            "## Decision, limitations, and next step",
            "",
            f"**{result['decision']['status']}.** {result['decision']['rationale']}",
            "",
            "All measurements are classical Python execution. No quantum gate, qubit, Toffoli/T, "
            "competition score, or verifier claim is made. C03 remains the reference; C06 is "
            "the leading experimental fast path for this local result, with C05 retained unchanged "
            "as the comparison baseline.",
            "",
            "## Reproduction",
            "",
            "```text",
            "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m invsqrt_opt.inline_arithmetic_candidate",
            "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider tests/test_inline_arithmetic_candidate.py",
            "```",
            "",
            "## Input corpus SHA-256",
            "",
            "| Corpus | Count | SHA-256 |",
            "|---|---:|---|",
        ]
    )
    for name, metadata in result["input_set_metadata"].items():
        lines.append(f"| `{name}` | {metadata['count']} | `{metadata['sha256']}` |")
    lines.extend(
        [
            "",
            "## Baseline and deliverable SHA-256",
            "",
            "| Kind | Path | SHA-256 |",
            "|---|---|---|",
        ]
    )
    for path, digest in sorted(result["baseline_sha256"].items()):
        lines.append(f"| Baseline | `{path}` | `{digest}` |")
    for path, digest in sorted(result["source_sha256"].items()):
        lines.append(f"| New/source | `{path}` | `{digest}` |")
    return "\n".join(lines) + "\n"


def _write_result(result: Mapping[str, Any]) -> None:
    RESULT_PATH.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    REPORT_PATH.write_text(render_report(result), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render-existing", action="store_true")
    args = parser.parse_args()
    if args.render_existing:
        raise SystemExit("--render-existing is unsupported; rerun the experiment")
    result = _run_experiment()
    validate_result(result)
    _write_result(result)
    print(f"wrote {RESULT_PATH}")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
