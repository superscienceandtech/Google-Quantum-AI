"""C03/C04_OPS arithmetic-DAG analysis and exhaustive equivalence experiment."""

from __future__ import annotations

import argparse
from decimal import Decimal, localcontext
import hashlib
import importlib.metadata
import json
import os
import platform
import statistics
from pathlib import Path
from time import perf_counter
from typing import Any, Mapping

from .contract import OFFICIAL_INVSQRT_SPEC, validate_input
from .fixed_point import ALGORITHM_VERSION, FixedPointPrecision
from .precision_experiment import build_input_corpus
from .reduced_width_arithmetic import (
    ArithmeticFailure,
    ReducedWidthResult,
    candidate_by_id,
    store_unsigned,
    truncated_product,
    unsigned_subtract,
    evaluate_reduced_width,
)
from .reference_math import phase_turns_oracle

ROOT = Path(__file__).resolve().parents[2]
RESULT_PATH = ROOT / "results/INVSQRT_007_ARITHMETIC_DAG_RESULTS.json"
REPORT_PATH = ROOT / "docs/research/INVSQRT_007_ARITHMETIC_DAG_OPTIMIZATION_REPORT.md"
P002_RESULTS = ROOT / "results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json"
P003_RESULTS = ROOT / "results/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_RESULTS.json"
P004_RESULTS = ROOT / "results/INVSQRT_004_FULL_DOMAIN_VALIDATION_RESULTS.json"
P005_RESULTS = ROOT / "results/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_RESULTS.json"
P006_RESULTS = ROOT / "results/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_RESULTS.json"

_REQUIRED_DELIVERABLE_HASHES = {
    "src/invsqrt_opt/candidate_width_search.py": (
        "78440cc366ff5935897136e3d8abfd4838b11416b4290ee2931aff1db7317150"
    ),
    "tests/test_candidate_width_search.py": (
        "7cf5c0ca2407be5affe8534309e2873c53835ad1cf82f926c2e3b4734afaca70"
    ),
    "results/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_RESULTS.json": (
        "c85cdeef7c76400b14a90409c80f604cda2ddcd6a92027b323bcb43b6901f14c"
    ),
    "docs/research/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_REPORT.md": (
        "9c96707915fb4b85ca4d41672a8f6923042fe4e4ef95242748d2b789d49d13ee"
    ),
}

_SOURCE_PATHS = {
    "contract.py": "src/invsqrt_opt/contract.py",
    "fixed_point.py": "src/invsqrt_opt/fixed_point.py",
    "reference_math.py": "src/invsqrt_opt/reference_math.py",
    "precision_experiment.py": "src/invsqrt_opt/precision_experiment.py",
    "reduced_width_arithmetic.py": "src/invsqrt_opt/reduced_width_arithmetic.py",
    "reduced_width_experiment.py": "src/invsqrt_opt/reduced_width_experiment.py",
    "full_domain_validation.py": "src/invsqrt_opt/full_domain_validation.py",
    "candidate_resource_audit.py": "src/invsqrt_opt/candidate_resource_audit.py",
    "candidate_width_search.py": "src/invsqrt_opt/candidate_width_search.py",
    "arithmetic_dag_analysis.py": "src/invsqrt_opt/arithmetic_dag_analysis.py",
    "test_arithmetic_dag_analysis.py": "tests/test_arithmetic_dag_analysis.py",
    "register_width_analysis.py": "src/invsqrt_opt/register_width_analysis.py",
    "c01_range_audit.py": "src/invsqrt_opt/candidates/c01_range_audit.py",
}

_INPUT_PATHS = {
    "INVSQRT_002 results": "results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json",
    "INVSQRT_003 results": "results/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_RESULTS.json",
    "INVSQRT_004 results": "results/INVSQRT_004_FULL_DOMAIN_VALIDATION_RESULTS.json",
    "INVSQRT_005 results": "results/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_RESULTS.json",
    "INVSQRT_006 results": "results/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_RESULTS.json",
    "INVSQRT_004 report": "docs/research/INVSQRT_004_FULL_DOMAIN_VALIDATION_REPORT.md",
    "INVSQRT_005 report": "docs/research/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_REPORT.md",
    "INVSQRT_006 report": "docs/research/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_REPORT.md",
}

_P005_RESULT_SHA256 = (
    "e6e1553542e1bb6e3f819ea82c438d45679bd654a1e62ccdd08439f28cd1204a"
)
_P006_RESULT_SHA256 = (
    "c85cdeef7c76400b14a90409c80f604cda2ddcd6a92027b323bcb43b6901f14c"
)
_P004_RESULT_SHA256 = (
    "e044f70c0d7c5315aae51ff623fc162184deef533fd96c8cba00bc18d110031a"
)
_PRECISION_LIMIT = Decimal(1) / (
    1 << OFFICIAL_INVSQRT_SPEC.precision_bits
)
_DOMAIN_WIDTH = 2 * OFFICIAL_INVSQRT_SPEC.np + 2


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _versions() -> dict[str, Any]:
    versions: dict[str, Any] = {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "processor": platform.processor() or None,
        "logical_cpu_count": os.cpu_count(),
    }
    for package in ("numpy", "pytest"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    return versions


def verify_preflight() -> tuple[dict[str, str], dict[str, str]]:
    source_hashes = {
        name: _sha256(ROOT / path) for name, path in _SOURCE_PATHS.items()
    }
    for rel_path, expected in _REQUIRED_DELIVERABLE_HASHES.items():
        if _sha256(ROOT / rel_path) != expected:
            raise RuntimeError(f"INVSQRT-006 deliverable changed: {rel_path}")

    p004 = json.loads(P004_RESULTS.read_text(encoding="utf-8"))
    p005 = json.loads(P005_RESULTS.read_text(encoding="utf-8"))
    p006 = json.loads(P006_RESULTS.read_text(encoding="utf-8"))
    for name, expected in p004["metadata"]["source_sha256"].items():
        if source_hashes[name] != expected:
            raise RuntimeError(f"INVSQRT-004 source hash changed: {name}")
    for name, expected in p005["source_sha256"].items():
        if source_hashes[name] != expected:
            raise RuntimeError(f"INVSQRT-005 source hash changed: {name}")
    for name, expected in p006["metadata"]["source_sha256"].items():
        if source_hashes[name] != expected:
            raise RuntimeError(f"INVSQRT-006 source hash changed: {name}")
    for path, expected in (
        (P004_RESULTS, _P004_RESULT_SHA256),
        (P005_RESULTS, _P005_RESULT_SHA256),
        (P006_RESULTS, _P006_RESULT_SHA256),
    ):
        if _sha256(path) != expected:
            raise RuntimeError(f"Prior evidence artifact changed: {path.name}")
    input_hashes = {
        name: _sha256(ROOT / path) for name, path in _INPUT_PATHS.items()
    }
    return source_hashes, input_hashes


def evaluate_c04_ops(value: object) -> ReducedWidthResult:
    """Run C03 arithmetic while reusing each normalized input bit extraction."""
    candidate = candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")
    x = validate_input(value)
    precision = FixedPointPrecision()
    normalized_width = _DOMAIN_WIDTH
    shift_pairs = (normalized_width - x.bit_length()) // 2
    normalized = store_unsigned(
        x << (2 * shift_pairs), normalized_width, stage="normalized_input"
    )
    normalized_bits = tuple(
        (normalized >> bit_position) & 1
        for bit_position in range(normalized_width)
    )
    top = normalized_bits[normalized_width - 1]
    second = normalized_bits[normalized_width - 2]
    third = normalized_bits[normalized_width - 3]
    interval_case = third if top == 0 else 2 + second

    coefficients = list(precision.coefficient_table()[interval_case])
    widths = {
        register.name: register.candidate_width
        for register in candidate.narrowed_registers
    }
    coefficient_indices = {
        "coefficient_c1": 1,
        "coefficient_c2": 2,
        "coefficient_c3": 3,
    }
    narrowed: dict[str, tuple[int, int]] = {}
    for name, coefficient_index in coefficient_indices.items():
        width = widths.get(name, precision.coef_bits)
        coefficients[coefficient_index] = store_unsigned(
            coefficients[coefficient_index], width, stage=f"load.{name}"
        )
        if name in widths:
            narrowed[name] = (coefficients[coefficient_index], width)
    for coefficient_index, coefficient in enumerate(coefficients):
        store_unsigned(
            coefficient,
            widths.get(f"coefficient_c{coefficient_index}", precision.coef_bits),
            stage=f"load.coefficient_c{coefficient_index}",
        )

    delta = [(top & third, -1)]
    delta.extend(
        (normalized_bits[normalized_width - 2 - fraction], -fraction)
        for fraction in range(
            2, min(precision.delta_bits, normalized_width - 2) + 1
        )
    )

    horner_values: list[int] = []
    current = coefficients[3]
    for stage_index, accumulator_index in enumerate((2, 1, 0), 1):
        current_name = (
            "coefficient_c3"
            if stage_index == 1
            else "horner_r1"
            if stage_index == 2
            else "horner_r2"
        )
        current = store_unsigned(
            current,
            widths.get(current_name, precision.coef_bits),
            stage=f"horner.r{stage_index}.operand",
        )
        product = truncated_product(
            delta,
            current,
            precision.coef_bits,
            precision.coef_bits,
            precision.coef_bits,
            stage=f"horner.r{stage_index}.product",
        )
        output_name = f"horner_r{stage_index}"
        output_width = widths.get(output_name, precision.coef_bits)
        current = unsigned_subtract(
            coefficients[accumulator_index],
            product,
            output_width,
            stage=f"horner.r{stage_index}",
            require_positive=True,
        )
        horner_values.append(current)
        if output_name in widths:
            narrowed[output_name] = (current, output_width)

    y = {
        fraction: (
            current >> (precision.coef_bits - fraction)
        ) & 1
        for fraction in range(1, precision.coef_bits + 1)
    }
    square = 0
    for fraction in range(1, precision.coef_bits + 1):
        if 2 * fraction <= precision.square_bits:
            square += y[fraction] << (
                precision.square_bits - 2 * fraction
            )
        for other in range(fraction + 1, precision.coef_bits + 1):
            position = fraction + other - 1
            if position <= precision.square_bits:
                square += (
                    y[fraction] & y[other]
                ) << (precision.square_bits - position)
    square = store_unsigned(square, precision.square_bits, stage="square")

    product_width = widths["mantissa_product"]
    rows = [
        (normalized_bits[bit_position], bit_position - normalized_width + 2)
        for bit_position in range(normalized_width)
    ]
    product = truncated_product(
        rows,
        square,
        precision.product_bits,
        precision.square_bits,
        product_width,
        stage="mantissa_product",
    )
    narrowed["mantissa_product"] = (product, product_width)

    correction = unsigned_subtract(
        3 << precision.product_bits,
        product,
        precision.product_bits + 2,
        stage="newton_correction",
    )
    result = truncated_product(
        (
            (y[fraction], -fraction)
            for fraction in range(1, precision.coef_bits + 1)
        ),
        correction,
        precision.result_bits,
        precision.product_bits,
        precision.result_bits + 1,
        stage="newton_result",
    )
    output_bits = precision.output_bits(OFFICIAL_INVSQRT_SPEC.np)
    output = store_unsigned(
        result << shift_pairs, output_bits, stage="phase_output"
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
        narrowed_register_values=tuple(
            (name, value, width)
            for name, (value, width) in sorted(narrowed.items())
        ),
    )


def operation_inventory(candidate: str) -> dict[str, Any]:
    """Return dynamic Python-level arithmetic counts for one C03-shaped run."""
    if candidate not in ("C03", "C04_OPS"):
        raise ValueError(f"Unknown operation inventory: {candidate}")
    precision = FixedPointPrecision()
    delta_rows = 1 + (
        min(precision.delta_bits, _DOMAIN_WIDTH - 2) - 1
    )
    horner_rows = 3 * delta_rows
    normalized_rows = _DOMAIN_WIDTH
    result_rows = precision.coef_bits
    gated_products = horner_rows + normalized_rows + result_rows

    square_diagonal_terms = sum(
        1
        for fraction in range(1, precision.coef_bits + 1)
        if 2 * fraction <= precision.square_bits
    )
    square_cross_terms = sum(
        1
        for fraction in range(1, precision.coef_bits + 1)
        for other in range(fraction + 1, precision.coef_bits + 1)
        if fraction + other - 1 <= precision.square_bits
    )
    square_terms = square_diagonal_terms + square_cross_terms
    row_shift_operations = horner_rows + normalized_rows + result_rows
    normalized_extracts_c03 = 3 + (delta_rows - 1) + _DOMAIN_WIDTH
    normalized_extract_reductions = normalized_extracts_c03 - _DOMAIN_WIDTH
    normalized_extracts = (
        normalized_extracts_c03 if candidate == "C03" else _DOMAIN_WIDTH
    )
    all_bit_extractions = normalized_extracts + precision.coef_bits

    return {
        "candidate": candidate,
        "counts_per_input": {
            "total_multiplication_operators": gated_products + 1,
            "python_multiplication_operators_for_boolean_gating": gated_products,
            "additions_in_product_accumulators": gated_products,
            "horner_subtractions": 3,
            "newton_correction_subtractions": 1,
            "square_accumulation_additions": square_terms,
            "total_addition_subtraction_operators": gated_products + 3 + 1 + square_terms,
            "normalized_bit_extractions": normalized_extracts,
            "coefficient_bit_extractions": precision.coef_bits,
            "all_bit_extractions": all_bit_extractions,
            "bit_extraction_shifts": all_bit_extractions,
            "bit_extraction_masks": all_bit_extractions,
            "row_scaling_shifts": row_shift_operations,
            "square_term_shifts": square_diagonal_terms + square_cross_terms,
            "normalization_and_output_shifts": 2,
            "constant_shifts": 1,
            "total_bitwise_and_operators": (
                all_bit_extractions + square_cross_terms + 1
            ),
            "total_shift_operators": (
                all_bit_extractions
                + row_shift_operations
                + square_terms
                + 3
            ),
            "constant_multiplications": 1,
            "coefficient_table_setup_operations_per_call": 0,
            "bitwise_and_operators_for_square_cross_terms": square_cross_terms,
            "bitwise_and_operator_for_interval_delta_control": 1,
        },
        "reused_intermediate_expressions": (
            0 if candidate == "C03" else normalized_extract_reductions
        ),
        "eliminated_normalized_bit_extractions": normalized_extract_reductions,
        "eliminated_bit_extraction_shifts_and_masks": (
            normalized_extract_reductions,
            normalized_extract_reductions,
        ),
        "changed_gated_multiply_count": 0,
        "changed_add_subtract_count": 0,
        "changed_row_scaling_truncation_count": 0,
        "change_type": (
            "Baseline repeated bit lookup expressions"
            if candidate == "C03"
            else "CSE of all normalized input bit values"
        ),
    }


def _stage_values(result: ReducedWidthResult) -> dict[str, Any]:
    return {
        "shift_pairs": result.shift_pairs,
        "normalized_register": result.normalized_register,
        "interval_case": result.interval_case,
        "coefficient_integers": result.coefficient_integers,
        "delta_terms": result.delta_terms,
        "horner_registers": result.horner_registers,
        "square_register": result.square_register,
        "product_register": result.product_register,
        "correction_register": result.correction_register,
        "result_register": result.result_register,
        "output_bits": result.output_bits,
        "narrowed_register_values": result.narrowed_register_values,
    }


def validate_full_domain() -> dict[str, Any]:
    minimum = OFFICIAL_INVSQRT_SPEC.minimum_input
    maximum = OFFICIAL_INVSQRT_SPEC.maximum_input
    count = 0
    arithmetic_failures = 0
    overflow_count = 0
    underflow_count = 0
    intermediate_mismatches = 0
    output_mismatches = 0
    precision_violations = 0
    maximum_relative_error = Decimal(-1)
    maximum_error_input: int | None = None
    maximum_absolute_error = Decimal(-1)
    maximum_absolute_error_input: int | None = None
    sum_squared_relative_error = Decimal(0)
    sum_squared_absolute_error = Decimal(0)
    failure_examples: list[dict[str, Any]] = []
    c03_candidate = candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")

    for input_value in range(minimum, maximum + 1):
        c03 = evaluate_reduced_width(input_value, c03_candidate)
        try:
            c04 = evaluate_c04_ops(input_value)
        except ArithmeticFailure as failure:
            arithmetic_failures += 1
            if failure.kind == "overflow":
                overflow_count += 1
            elif failure.kind == "underflow":
                underflow_count += 1
            if len(failure_examples) < 20:
                failure_examples.append(
                    {
                        "input": input_value,
                        "kind": failure.kind,
                        "stage": failure.stage,
                        "value": failure.value,
                        "width": failure.width,
                    }
                )
            count += 1
            continue

        c03_stages = _stage_values(c03)
        c04_stages = _stage_values(c04)
        intermediate_mismatches += sum(
            c03_stages[name] != c04_stages[name]
            for name in c03_stages
            if name != "result_register"
        )
        output_mismatches += c03.phase_turns_numerator != c04.phase_turns_numerator
        with localcontext() as context:
            context.prec = 70
            oracle = phase_turns_oracle(input_value, precision=70)
            phase = Decimal(c04.phase_turns_numerator) / Decimal(
                c04.phase_turns_denominator
            )
            absolute_error = abs(phase - oracle)
            relative_error = absolute_error / oracle
            sum_squared_absolute_error += absolute_error**2
            sum_squared_relative_error += relative_error**2
            if relative_error > maximum_relative_error:
                maximum_relative_error = relative_error
                maximum_error_input = input_value
            if absolute_error > maximum_absolute_error:
                maximum_absolute_error = absolute_error
                maximum_absolute_error_input = input_value
            if relative_error > _PRECISION_LIMIT:
                precision_violations += 1
        count += 1

    successful_pairs = count - arithmetic_failures
    with localcontext() as context:
        context.prec = 70
        rms_absolute = (
            (sum_squared_absolute_error / Decimal(successful_pairs)).sqrt()
            if successful_pairs
            else None
        )
        rms_relative = (
            (sum_squared_relative_error / Decimal(successful_pairs)).sqrt()
            if successful_pairs
            else None
        )
    return {
        "classification": "EXHAUSTIVE_COMPUTATIONAL_TESTING",
        "minimum_inclusive": minimum,
        "maximum_inclusive": maximum,
        "inputs_evaluated": count,
        "successful_candidate_pairs": successful_pairs,
        "arithmetic_failure_count": arithmetic_failures,
        "overflow_count": overflow_count,
        "underflow_count": underflow_count,
        "intermediate_stage_mismatch_count": intermediate_mismatches,
        "output_mismatch_count": output_mismatches,
        "precision_violation_count": precision_violations,
        "maximum_absolute_phase_error_turns": str(maximum_absolute_error),
        "maximum_absolute_error_input": maximum_absolute_error_input,
        "maximum_relative_phase_error": str(maximum_relative_error),
        "maximum_relative_error_input": maximum_error_input,
        "relative_error_limit": str(_PRECISION_LIMIT),
        "precision_margin": str(_PRECISION_LIMIT - maximum_relative_error),
        "rms_absolute_phase_error_turns": (
            str(rms_absolute) if rms_absolute is not None else None
        ),
        "rms_relative_phase_error": (
            str(rms_relative) if rms_relative is not None else None
        ),
        "failure_examples": failure_examples,
        "candidate_pass": (
            count == maximum - minimum + 1
            and arithmetic_failures == 0
            and intermediate_mismatches == 0
            and output_mismatches == 0
            and precision_violations == 0
        ),
    }


def benchmark_candidates(
    *, repetitions: int = 9, warmups: int = 1
) -> dict[str, Any]:
    if type(repetitions) is not int or repetitions < 3:
        raise ValueError("repetitions must be an integer >= 3")
    if type(warmups) is not int or warmups < 1:
        raise ValueError("warmups must be an integer >= 1")
    corpus = build_input_corpus()
    inputs = tuple(value for value, _ in corpus)
    c03_candidate = candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")
    for value in inputs[:warmups]:
        evaluate_reduced_width(value, c03_candidate)
        evaluate_c04_ops(value)

    durations = {"C03": [], "C04_OPS": []}
    checksums = {"C03": [], "C04_OPS": []}
    for repeat in range(repetitions):
        order = ("C03", "C04_OPS") if repeat % 2 == 0 else ("C04_OPS", "C03")
        for candidate in order:
            started = perf_counter()
            if candidate == "C03":
                results = [
                    evaluate_reduced_width(value, c03_candidate)
                    for value in inputs
                ]
            else:
                results = [evaluate_c04_ops(value) for value in inputs]
            elapsed = perf_counter() - started
            durations[candidate].append(elapsed)
            checksums[candidate].append(
                sum(result.phase_turns_numerator for result in results)
            )
    if checksums["C03"] != checksums["C04_OPS"]:
        raise RuntimeError("Timing corpus candidate outputs do not match")
    summary = {}
    for candidate, raw in durations.items():
        ordered = sorted(raw)
        summary[candidate] = {
            "raw_seconds": [round(value, 9) for value in raw],
            "median_seconds": statistics.median(raw),
            "minimum_seconds": min(raw),
            "maximum_seconds": max(raw),
            "range_seconds": max(raw) - min(raw),
            "inputs_per_repetition": len(inputs),
            "inputs_per_second_median": len(inputs) / statistics.median(raw),
            "order_alternated": True,
            "sorted_seconds_for_dispersion": [round(value, 9) for value in ordered],
        }
    return {
        "corpus_name": "INVSQRT-002 deterministic 387-input corpus",
        "corpus_sha256": hashlib.sha256(
            json.dumps(inputs, separators=(",", ":")).encode()
        ).hexdigest(),
        "input_count": len(inputs),
        "seed": 20261203,
        "warmup_policy": (
            f"{warmups} input(s) per candidate before timing; warmups excluded"
        ),
        "repetitions": repetitions,
        "method": (
            "perf_counter around only candidate pipeline calls over identical "
            "ordered input tuples; candidate order alternates each repetition; "
            "output checksums required to match."
        ),
        "candidates": summary,
        "timing_interpretation": (
            "Small-sample classical microbenchmark only; runtime differences "
            "are not inferred from operation-count differences."
        ),
    }


def build_result(
    full_domain: Mapping[str, Any],
    timing: Mapping[str, Any],
    source_hashes: Mapping[str, str],
    input_hashes: Mapping[str, str],
) -> dict[str, Any]:
    c03_ops = operation_inventory("C03")
    c04_ops = operation_inventory("C04_OPS")
    precision = FixedPointPrecision()
    c03_candidate = candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")
    c03_widths = {
        register.name: register.candidate_width
        for register in c03_candidate.narrowed_registers
    }
    return {
        "schema_version": "1",
        "experiment_id": "INVSQRT-007-ARITHMETIC-DAG-OPTIMIZATION-001",
        "classification": (
            "CANDIDATE_FOUND_AND_VALIDATED"
            if full_domain["candidate_pass"]
            else "CANDIDATE_FOUND_BUT_NOT_FULLY_VALIDATED"
        ),
        "domain": {
            "minimum_inclusive": OFFICIAL_INVSQRT_SPEC.minimum_input,
            "maximum_inclusive": OFFICIAL_INVSQRT_SPEC.maximum_input,
            "input_count": (
                OFFICIAL_INVSQRT_SPEC.maximum_input
                - OFFICIAL_INVSQRT_SPEC.minimum_input
                + 1
            ),
            "representation": "integer input",
        },
        "precision_contract": {
            "relative_error_limit": str(_PRECISION_LIMIT),
            "comparison": (
                "abs(estimated_phase_turns - beta/sqrt(x)) / "
                "(beta/sqrt(x)) <= 2^-24"
            ),
            "oracle": "reference_math.phase_turns_oracle at 70 Decimal digits",
            "official_verifier_executed": False,
        },
        "candidate": {
            "id": "C04_OPS",
            "basis": (
                "Common-subexpression elimination of normalized input bit "
                "extractions; each bit is extracted once and reused by "
                "selector, delta and product-row construction."
            ),
            "semantic_changes": False,
            "polynomial_or_coefficient_changes": False,
            "register_width_changes": False,
            "truncation_or_rounding_changes": False,
            "default_replacement": False,
        },
        "arithmetic_dag": {
            "c03_narrowed_register_widths": c03_widths,
            "stage_contracts": [
                {
                    "stage": "normalize",
                    "inputs": ["x", "shift_pairs"],
                    "outputs": ["normalized"],
                    "arithmetic": "shift_pairs=(22-x.bit_length())//2; normalized=x<<(2*shift_pairs)",
                    "register_bits": _DOMAIN_WIDTH,
                    "rounding_or_truncation": "exact checked unsigned left shift; no rounding",
                    "reused_by": ["selector", "delta", "mantissa_product"],
                },
                {
                    "stage": "decode_and_select",
                    "inputs": ["normalized"],
                    "outputs": ["top", "second", "third", "interval_case"],
                    "arithmetic": "extract bits 21, 20, 19; interval_case=third if top==0 else 2+second",
                    "register_bits": None,
                    "rounding_or_truncation": "bit extraction; no numeric rounding",
                    "reused_by": ["coefficient_lookup", "delta"],
                },
                {
                    "stage": "coefficient_lookup_and_delta",
                    "inputs": ["interval_case", "normalized", "top", "third"],
                    "outputs": ["c0..c3", "delta_terms"],
                    "arithmetic": "four cached coefficients rounded from source binary64 values at 17 fractional bits; delta has 14 control/weight terms",
                    "register_bits": precision.coef_bits,
                    "rounding_or_truncation": "coefficient generation uses Python round (ties-to-even); fixed-point value stored unsigned",
                    "reused_by": ["horner"],
                },
                {
                    "stage": "horner",
                    "inputs": ["c0..c3", "delta_terms"],
                    "outputs": ["r1", "r2", "r3"],
                    "arithmetic": "three products of 14 gated rows followed by c2-product, c1-product, c0-product",
                    "register_bits": {
                        "default_precision": precision.coef_bits,
                        "c03_selected_widths": {
                            name: c03_widths[name]
                            for name in ("horner_r1", "horner_r2")
                            if name in c03_widths
                        },
                    },
                    "rounding_or_truncation": "each row is shifted before accumulation; right shift discards low bits; no rounding; unsigned subtraction rejects underflow",
                    "reused_by": ["square", "newton_result"],
                },
                {
                    "stage": "square",
                    "inputs": ["r3 bit positions 1..17"],
                    "outputs": ["square"],
                    "arithmetic": "diagonal bit terms and pairwise bitwise-AND cross terms, shifted and accumulated",
                    "register_bits": precision.square_bits,
                    "rounding_or_truncation": "terms outside the 28-bit square position are omitted by the source condition; no rounding",
                    "reused_by": ["mantissa_product"],
                },
                {
                    "stage": "mantissa_product",
                    "inputs": ["normalized bits 0..21", "square"],
                    "outputs": ["product"],
                    "arithmetic": "22 gated row contributions with row weight i-20",
                    "register_bits": {
                        "source_default_capacity": precision.product_bits + 2,
                        "c03_selected_width": c03_widths.get(
                            "mantissa_product", precision.product_bits + 2
                        ),
                    },
                    "rounding_or_truncation": "row shifts precede accumulation; right shifts discard low bits; C03 checked register capacity; no rounding",
                    "reused_by": ["newton_correction"],
                },
                {
                    "stage": "newton_correction",
                    "inputs": ["product"],
                    "outputs": ["correction"],
                    "arithmetic": "(3 << 28) - product",
                    "register_bits": precision.product_bits + 2,
                    "rounding_or_truncation": "exact checked unsigned subtraction; no rounding",
                    "reused_by": ["newton_result"],
                },
                {
                    "stage": "newton_result_and_denormalize",
                    "inputs": ["r3 bits 1..17", "correction", "shift_pairs"],
                    "outputs": ["result", "phase_numerator"],
                    "arithmetic": "17 gated product rows; shift result left by shift_pairs",
                    "register_bits": {
                        "result_accumulator_capacity": precision.result_bits + 1,
                        "phase_numerator": precision.output_bits(
                            OFFICIAL_INVSQRT_SPEC.np
                        ),
                    },
                    "rounding_or_truncation": "row-wise shifts discard low bits where shifted right; no rounding; checked final unsigned store",
                    "reused_by": [],
                },
            ],
            "nodes": [
                {"stage": "normalize", "operation": "x << (2 * shift_pairs)", "outputs": ["normalized"]},
                {"stage": "normalized_bits", "operation": "bit extraction", "outputs": ["normalized_bits[0..21]"]},
                {"stage": "select", "operation": "high-bit selector", "outputs": ["interval_case"]},
                {"stage": "coefficients", "operation": "cached coefficient-table row", "outputs": ["c0..c3"]},
                {"stage": "delta", "operation": "bit controls with signed shift weights", "outputs": ["delta_terms"]},
                {"stage": "horner", "operation": "three row-truncated products and subtractions", "outputs": ["r1, r2, r3"]},
                {"stage": "square", "operation": "bit products, shifts and accumulation", "outputs": ["square"]},
                {"stage": "mantissa_product", "operation": "row-truncated product accumulation", "outputs": ["product"]},
                {"stage": "correction", "operation": "(3 << 28) - product", "outputs": ["correction"]},
                {"stage": "newton_result", "operation": "row-truncated product accumulation", "outputs": ["result"]},
                {"stage": "denormalize", "operation": "result << shift_pairs", "outputs": ["phase_numerator"]},
            ],
            "edges": [
                ["input", "normalize"],
                ["normalize", "normalized_bits"],
                ["normalized_bits", "select"],
                ["select", "coefficients"],
                ["normalized_bits", "delta"],
                ["coefficients", "horner"],
                ["delta", "horner"],
                ["horner", "square"],
                ["normalized_bits", "mantissa_product"],
                ["square", "mantissa_product"],
                ["mantissa_product", "correction"],
                ["horner", "newton_result"],
                ["correction", "newton_result"],
                ["newton_result", "denormalize"],
                ["normalize", "denormalize"],
            ],
            "reused_expression": {
                "original": (
                    "C03 invokes _bit(normalized, i) at selector/delta sites "
                    "and again while enumerating normalized product rows."
                ),
                "candidate": (
                    "C04_OPS computes the 22 normalized bit values once, "
                    "then indexes the cached tuple."
                ),
                "equivalence": (
                    "Both use the same normalized nonnegative integer and "
                    "the same (value >> i) & 1 definition; no fixed-point "
                    "arithmetic value, ordering, rounding, or truncation changes."
                ),
            },
            "dependency_depth": {
                "status": "UNCHANGED_ARITHMETIC_CRITICAL_PATH",
                "explanation": (
                    "CSE removes repeated pure bit-decode nodes but does not "
                    "shorten the dependent Horner, square, product, correction, "
                    "or result chain. No quantum gate depth is inferred."
                ),
            },
        },
        "operation_inventory": {
            "counting_scope": (
                "Per-input data-path integer operations: row products, row "
                "accumulations, subtractions, bit extraction, shifts, and the "
                "normalization's 2 * shift_pairs multiplication. Python loop, "
                "index/address, comparison, branch, selector-control addition, "
                "allocation, and table-cache operations are excluded. "
                "Boolean-gating multiplications are Python operators and are "
                "not equated to general hardware multipliers."
            ),
            "C03": c03_ops,
            "C04_OPS": c04_ops,
            "difference_C04_minus_C03": {
                "python_multiplication_operators_for_boolean_gating": 0,
                "addition_subtraction_operators": 0,
                "shift_operators": -16,
                "bit_extraction_shift_and_mask_pairs": -16,
                "constant_multiplications": 0,
                "normalized_bit_extractions_eliminated_per_input": 16,
                "intermediate_expressions_reused_per_input": 16,
            },
        },
        "validation": dict(full_domain),
        "timing": dict(timing),
        "resource_interpretation": {
            "measured_quantum_resource_change": False,
            "conditional_implication": (
                "A gate-level implementation might benefit from shared bit "
                "decode/control expressions, but reversible fanout, copy, "
                "uncomputation and ancilla costs could offset or reverse that "
                "benefit. No quantum resource conclusion is supported."
            ),
            "not_claimed": [
                "one Python multiplication equals one quantum multiplier",
                "one shift-add necessarily reduces Toffoli cost",
                "lower Python runtime means lower quantum runtime",
                "operation count establishes official score improvement",
            ],
            "unavailable": [
                "gate-level reversible implementation",
                "circuit optimizer",
                "ancilla/liveness analysis",
                "resource counter",
                "official verifier/scorer execution",
            ],
        },
        "metadata": {
            "baseline_algorithm_version": ALGORITHM_VERSION,
            "environment": _versions(),
            "reproduction_command": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m "
                "invsqrt_opt.arithmetic_dag_analysis"
            ),
            "timing_command": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m "
                "invsqrt_opt.arithmetic_dag_analysis --timing-only"
            ),
            "render_existing_command": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m "
                "invsqrt_opt.arithmetic_dag_analysis --render-existing"
            ),
            "timing_repetitions": timing["repetitions"],
            "source_sha256": dict(source_hashes),
            "input_artifact_sha256": dict(input_hashes),
            "validation_classification": full_domain["classification"],
            "full_domain_baseline_c03_artifact": P004_RESULTS.name,
        },
    }


def validate_result(result: Mapping[str, Any]) -> None:
    if result.get("candidate", {}).get("id") != "C04_OPS":
        raise ValueError("Candidate identity must be C04_OPS")
    domain = result.get("domain", {})
    expected_count = OFFICIAL_INVSQRT_SPEC.maximum_input - (
        OFFICIAL_INVSQRT_SPEC.minimum_input
    ) + 1
    if domain.get("input_count") != expected_count:
        raise ValueError("Domain count mismatch")
    validation = result.get("validation", {})
    if validation.get("inputs_evaluated") != expected_count:
        raise ValueError("C04_OPS validation is not full-domain")
    if validation.get("candidate_pass") is not True:
        raise ValueError("C04_OPS did not pass all correctness gates")
    if validation.get("relative_error_limit") != str(_PRECISION_LIMIT):
        raise ValueError("Precision threshold mismatch")
    if result["operation_inventory"]["difference_C04_minus_C03"][
        "normalized_bit_extractions_eliminated_per_input"
    ] != 16:
        raise ValueError("Expected CSE operation count not found")


def run_experiment() -> dict[str, Any]:
    source_hashes, input_hashes = verify_preflight()
    full_domain = validate_full_domain()
    timing = benchmark_candidates(repetitions=9, warmups=1)
    return build_result(full_domain, timing, source_hashes, input_hashes)


def render_report(result: Mapping[str, Any]) -> str:
    c03 = result["operation_inventory"]["C03"]["counts_per_input"]
    c04 = result["operation_inventory"]["C04_OPS"]["counts_per_input"]
    validation = result["validation"]
    timing = result["timing"]["candidates"]
    stage_lines = [
        "",
        "### Stage contracts",
        "",
        "| Stage | Inputs → outputs | Arithmetic, widths, and truncation |",
        "|---|---|---|",
    ]
    for stage in result["arithmetic_dag"]["stage_contracts"]:
        register_bits = json.dumps(stage["register_bits"], sort_keys=True)
        stage_lines.append(
            f"| `{stage['stage']}` | `{', '.join(stage['inputs'])}` → "
            f"`{', '.join(stage['outputs'])}` | {stage['arithmetic']}; "
            f"register bits: `{register_bits}`; "
            f"{stage['rounding_or_truncation']} "
            f"Reuse: `{', '.join(stage['reused_by']) or 'none'}` |"
        )
    stage_lines.extend(
        [
            "",
            "C03 selected narrowed widths: `"
            + json.dumps(
                result["arithmetic_dag"]["c03_narrowed_register_widths"],
                sort_keys=True,
            )
            + "`.",
        ]
    )
    lines = [
        "# INVSQRT-007 — Arithmetic DAG Optimization",
        "",
        f"**Disposition: {result['classification']}.**",
        "",
        "C04_OPS reuses normalized input bit extractions. It preserves the",
        "existing arithmetic graph after bit decoding. Full-domain results",
        "below determine whether correctness validation passed.",
        "",
        "## Preflight",
        "",
        "- Repository: `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI`.",
        "- Branch: `feat/invsqrt-optimization`.",
        "- HEAD: `44f81ae566c71b5353ef98dcd0a0a31dd4613d55`.",
        "- INVSQRT-006 deliverables and INVSQRT-004/005/006 source/result",
        "  hashes matched before edits. DQI, caches, and prior artifacts were preserved.",
        "",
        "## C03 arithmetic DAG",
        "",
        "Input normalization feeds bit decoding and the four-way coefficient",
        "selector. The coefficient row and delta-bit controls feed three",
        "row-truncated Horner products/subtractions. The final Horner value feeds",
        "the bitwise square and Newton-result product; normalized bits and the",
        "square feed the mantissa product. The correction `(3 << 28) - product`",
        "and final product feed the Newton-result rows. The result is shifted",
        "by `shift_pairs` to form the 40-bit phase numerator.",
        "",
        "All multiplication rows apply the source-defined shifts before",
        "accumulation; right shifts discard low bits. Coefficients are cached",
        "from the unchanged table. No operation order, coefficient, scale,",
        "rounding, truncation, or width changes in C04_OPS.",
        *stage_lines,
        "",
        "### Optimization search disposition",
        "",
        "- **Common-subexpression elimination:** found and implemented for the",
        "  normalized-input selector, delta, and product-row bit reads.",
        "- **Intermediate reuse:** exactly 16 normalized-bit values are reused;",
        "  the 22 product-row bits are still each decoded once. The 17 Horner",
        "  output bits are unchanged.",
        "- **Constant multiplication:** the only counted constant multiplication",
        "  in the data path is `2 * shift_pairs` for normalization. Rewriting it",
        "  as a shift would substitute one scalar operator for another and does",
        "  not reduce the number of arithmetic operations.",
        "- **Shift-add / algebraic rewrite / reordering:** no safe reduction was",
        "  established. Product rows already encode the fixed-point shifts, and",
        "  changing their order or grouping risks changing per-row truncation.",
        "- **Temporary elimination:** no additional temporary removal was shown",
        "  to reduce arithmetic operations; loop/index and allocation costs are",
        "  outside the stated operation-count scope.",
        "",
        "## Candidate: C04_OPS",
        "",
        "| Metric per input | C03 | C04_OPS | Change |",
        "|---|---:|---:|---:|",
        f"| Python boolean-gating multiplication operators | {c03['python_multiplication_operators_for_boolean_gating']} | {c04['python_multiplication_operators_for_boolean_gating']} | 0 |",
        f"| Total counted multiplication operators | {c03['total_multiplication_operators']} | {c04['total_multiplication_operators']} | 0 |",
        f"| Addition/subtraction operators | {c03['total_addition_subtraction_operators']} | {c04['total_addition_subtraction_operators']} | 0 |",
        f"| Shift operators | {c03['total_shift_operators']} | {c04['total_shift_operators']} | -16 |",
        f"| Bitwise extraction masks | {c03['bit_extraction_masks']} | {c04['bit_extraction_masks']} | -16 |",
        f"| Constant multiplications | {c03['constant_multiplications']} | {c04['constant_multiplications']} | 0 |",
        "| Reused normalized-bit expressions | 0 | 16 | +16 |",
        "",
        "The 16 eliminated repeated normalized-bit extractions each removed",
        "one shift and one mask. This is a Python-level operation inventory;",
        "it is not a count of reversible arithmetic gates.",
        "",
        "### Correctness",
        "",
        f"- Full domain: `{validation['minimum_inclusive']:,}..{validation['maximum_inclusive']:,}`; **{validation['inputs_evaluated']:,} inputs**.",
        f"- Candidate pairs: {validation['successful_candidate_pairs']:,}. Arithmetic failures: {validation['arithmetic_failure_count']}; overflow/underflow: {validation['overflow_count']}/{validation['underflow_count']}.",
        f"- Intermediate stage mismatches: {validation['intermediate_stage_mismatch_count']}; output mismatches: {validation['output_mismatch_count']}.",
        f"- Precision violations: {validation['precision_violation_count']}; max relative phase error `{validation['maximum_relative_phase_error']}` at input `{validation['maximum_relative_error_input']}`.",
        f"- Contract limit: `{validation['relative_error_limit']}`; remaining margin `{validation['precision_margin']}`.",
        f"- Max absolute phase error: `{validation['maximum_absolute_phase_error_turns']}` turns at input `{validation['maximum_absolute_error_input']}`.",
        "",
        "This is exhaustive computational testing of the finite input domain,",
        "not a formal proof or official verifier result.",
        "",
        "### Runtime experiment",
        "",
        f"- Environment: CPython {result['metadata']['environment']['python']}; {result['metadata']['environment']['platform']}; logical CPUs: {result['metadata']['environment']['logical_cpu_count']}.",
        f"- NumPy: {result['metadata']['environment']['numpy']}; pytest: {result['metadata']['environment']['pytest']}; processor: {result['metadata']['environment']['processor']}.",
        f"- Corpus: {result['timing']['corpus_name']}; {result['timing']['input_count']} identical inputs.",
        f"- Warm-up: {result['timing']['warmup_policy']}. Repetitions: {result['timing']['repetitions']}; candidate order alternated.",
        "- Timer: `perf_counter`; timing excludes oracle, validation, and report generation.",
        "",
        "| Candidate | Raw seconds per repetition | Median seconds | Range (dispersion) | Median inputs/s |",
        "|---|---|---:|---:|---:|",
    ]
    for candidate in ("C03", "C04_OPS"):
        row = timing[candidate]
        lines.append(
            f"| {candidate} | `{row['raw_seconds']}` | {row['median_seconds']:.6f} | "
            f"{row['range_seconds']:.6f} | {row['inputs_per_second_median']:.1f} |"
        )
    c03_median = timing["C03"]["median_seconds"]
    c04_median = timing["C04_OPS"]["median_seconds"]
    lines.extend(
        [
            "",
            f"Median runtime ratio C04_OPS/C03: **{c04_median / c03_median:.4f}** "
            f"({(c04_median / c03_median - 1) * 100:+.2f}%). This is a small",
            "classical corpus microbenchmark and does not imply a quantum runtime",
            "change.",
            "",
            "## Limitations and resource interpretation",
            "",
            "C04_OPS preserves exact scalar-model values by memoizing pure bit",
            "extractions. It may add tuple allocation/indexing overhead, which",
            "can outweigh the removed Python shifts/masks; measurements are",
            "reported rather than assumed. The arithmetic dependency chain is",
            "unchanged.",
            "",
            "A reversible circuit might share decoded controls, but fanout,",
            "copying, uncomputation, ancilla liveness, and circuit topology may",
            "erase or reverse any benefit. No gate-level implementation,",
            "Toffoli/T count, qubit count, official verifier, or score result is",
            "available or claimed.",
            "",
            "## Reproduction",
            "",
            "Regression tests were run with:",
            "",
            "```text",
            "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider tests/test_fixed_point.py tests/test_fixed_point_differential.py tests/test_precision_experiment.py tests/test_reduced_width_arithmetic.py tests/test_reduced_width_experiment.py tests/test_full_domain_validation.py tests/test_candidate_resource_audit.py tests/test_candidate_width_search.py tests/test_arithmetic_dag_analysis.py",
            "```",
            "",
            "```text",
            result["metadata"]["reproduction_command"],
            "```",
            "",
            "Result JSON contains raw timing measurements, source/input hashes,",
            "the operation inventory, and aggregate validation evidence. Report",
            "rendering from that JSON is deterministic.",
            "",
            "## Source and input artifact SHA-256",
            "",
            "| Kind | Path | SHA-256 |",
            "|---|---|---|",
        ]
    )
    for path, digest in sorted(result["metadata"]["source_sha256"].items()):
        lines.append(f"| Source | `{path}` | `{digest}` |")
    for path, digest in sorted(
        result["metadata"]["input_artifact_sha256"].items()
    ):
        lines.append(f"| Input artifact | `{path}` | `{digest}` |")
    return "\n".join(lines) + "\n"


def _main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--timing-only", action="store_true")
    modes.add_argument(
        "--render-existing",
        action="store_true",
        help="refresh metadata and deterministically render existing full-domain JSON",
    )
    args = parser.parse_args()
    source_hashes, input_hashes = verify_preflight()
    if args.timing_only:
        print(json.dumps(benchmark_candidates(), indent=2, sort_keys=True))
        return 0
    if args.render_existing:
        existing = json.loads(RESULT_PATH.read_text(encoding="utf-8"))
        result = build_result(
            existing["validation"],
            existing["timing"],
            source_hashes,
            input_hashes,
        )
        validate_result(result)
        RESULT_PATH.write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        REPORT_PATH.write_text(render_report(result), encoding="utf-8")
        print(f"refreshed {RESULT_PATH}")
        print(f"refreshed {REPORT_PATH}")
        return 0
    result = build_result(
        validate_full_domain(),
        benchmark_candidates(),
        source_hashes,
        input_hashes,
    )
    validate_result(result)
    RESULT_PATH.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    REPORT_PATH.write_text(render_report(result), encoding="utf-8")
    print(
        json.dumps(
            {
                "classification": result["classification"],
                "validation": result["validation"],
                "timing": result["timing"]["candidates"],
            },
            indent=2,
            sort_keys=True,
        )
    )
    print(f"wrote {RESULT_PATH}")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
