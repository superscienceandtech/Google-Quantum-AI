"""Exhaustive full-domain validation for INVSQRT reduced-width candidates."""

from __future__ import annotations

import argparse
from decimal import Decimal, localcontext
import hashlib
import importlib.metadata
import json
import platform
from pathlib import Path
from time import perf_counter
from typing import Any, Mapping

from .contract import OFFICIAL_INVSQRT_SPEC
from .fixed_point import (
    ALGORITHM_VERSION,
    FixedPointPrecision,
    fixed_point_reference,
)
from .precision_experiment import WIDTH_CANDIDATES, _PHASE_ERROR_LIMIT
from .reduced_width_arithmetic import (
    ArithmeticFailure,
    candidate_by_id,
    evaluate_reduced_width,
)
from .reference_math import phase_turns_oracle
from .reduced_width_experiment import P002_SOURCE_HASHES

RESULT_PATH = Path("results/INVSQRT_004_FULL_DOMAIN_VALIDATION_RESULTS.json")
P002_RESULT_PATH = Path("results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json")
P003_RESULT_PATH = Path("results/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_RESULTS.json")
_STAGE_NAMES = (
    "shift_pairs",
    "normalized_register",
    "interval_case",
    "coefficient_integers",
    "delta_terms",
    "horner_registers",
    "square_register",
    "product_register",
    "correction_register",
    "result_register",
)


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_hashes(root: Path) -> dict[str, str]:
    sources = {
        "fixed_point.py": "src/invsqrt_opt/fixed_point.py",
        "reference_math.py": "src/invsqrt_opt/reference_math.py",
        "precision_experiment.py": "src/invsqrt_opt/precision_experiment.py",
        "reduced_width_arithmetic.py": "src/invsqrt_opt/reduced_width_arithmetic.py",
        "reduced_width_experiment.py": "src/invsqrt_opt/reduced_width_experiment.py",
        "full_domain_validation.py": "src/invsqrt_opt/full_domain_validation.py",
        "register_width_analysis.py": "src/invsqrt_opt/register_width_analysis.py",
        "c01_range_audit.py": "src/invsqrt_opt/candidates/c01_range_audit.py",
    }
    return {
        name: _sha256(root / path)
        for name, path in sources.items()
    }


def _package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _candidate_accumulator(candidate_id: str) -> dict[str, Any]:
    candidate = candidate_by_id(candidate_id)
    return {
        "candidate_id": candidate_id,
        "candidate_configuration": candidate.to_dict(),
        "evaluated_inputs": 0,
        "arithmetic_failure_count": 0,
        "overflow_count": 0,
        "underflow_count": 0,
        "other_arithmetic_failure_count": 0,
        "precision_violation_count": 0,
        "intermediate_mismatch_count": 0,
        "inputs_with_intermediate_mismatch": 0,
        "stage_mismatch_counts": {name: 0 for name in _STAGE_NAMES},
        "output_mismatch_count": 0,
        "phase_outputs_compared": 0,
        "maximum_absolute_phase_error_turns": Decimal(-1),
        "maximum_absolute_error_input": None,
        "maximum_relative_phase_error": Decimal(-1),
        "maximum_relative_error_input": None,
        "sum_squared_absolute_error": Decimal(0),
        "sum_squared_relative_error": Decimal(0),
        "maximum_absolute_output_numerator_difference": 0,
        "worst_output_difference_input": None,
        "sum_squared_phase_difference": Decimal(0),
        "narrowed_stage_extrema": {
            entry.name: {
                "width": entry.candidate_width,
                "representable_minimum": 0,
                "representable_maximum": (1 << entry.candidate_width) - 1,
                "observed_minimum": None,
                "minimum_at": None,
                "observed_maximum": None,
                "maximum_at": None,
                "observed_value_equal_to_max": False,
                "input_with_value_equal_to_max": None,
                "observed_values_above_max": 0,
                "maximum_observed_overflow_excess": 0,
            }
            for entry in candidate.narrowed_registers
        },
        "failures": [],
        "runtime_seconds": Decimal(0),
        "inputs_per_second": None,
    }


def valid_domain_inputs() -> range:
    """Return all valid integer inputs, inclusive at both contract endpoints."""
    spec = OFFICIAL_INVSQRT_SPEC
    return range(spec.minimum_input, spec.maximum_input + 1)


def _candidate_stage_values(result: Any) -> dict[str, object]:
    return {
        "shift_pairs": result.shift_pairs,
        "normalized_register": result.normalized_register,
        "interval_case": result.interval_case,
        "coefficient_integers": list(result.coefficient_integers),
        "delta_terms": [list(term) for term in result.delta_terms],
        "horner_registers": list(result.horner_registers),
        "square_register": result.square_register,
        "product_register": result.product_register,
        "correction_register": result.correction_register,
        "result_register": result.result_register,
    }


def _baseline_stage_values(result: Any) -> dict[str, object]:
    return {
        "shift_pairs": result.shift_pairs,
        "normalized_register": result.normalized_register,
        "interval_case": result.interval_case,
        "coefficient_integers": list(result.coefficient_integers),
        "delta_terms": [list(term) for term in result.delta_terms],
        "horner_registers": list(result.horner_registers),
        "square_register": result.square_register,
        "product_register": result.product_register,
        "correction_register": result.correction_register,
        "result_register": result.result_register,
    }


def _update_extrema(
    accumulator: dict[str, Any],
    input_value: int,
    narrowed_values: tuple[tuple[str, int, int], ...],
) -> None:
    for name, value, width in narrowed_values:
        stage = accumulator["narrowed_stage_extrema"][name]
        if width != stage["width"]:
            raise ValueError(f"Candidate returned unexpected width for {name}")
        if value < stage["representable_minimum"]:
            raise ValueError(f"Candidate returned negative unsigned value at {name}")
        if (
            stage["observed_minimum"] is None
            or value < stage["observed_minimum"]
        ):
            stage["observed_minimum"] = value
            stage["minimum_at"] = input_value
        if (
            stage["observed_maximum"] is None
            or value > stage["observed_maximum"]
        ):
            stage["observed_maximum"] = value
            stage["maximum_at"] = input_value
        if value > stage["representable_maximum"]:
            stage["observed_values_above_max"] += 1
            stage["maximum_observed_overflow_excess"] = max(
                stage["maximum_observed_overflow_excess"],
                value - stage["representable_maximum"],
            )
        if value == stage["representable_maximum"]:
            stage["observed_value_equal_to_max"] = True
            if stage["input_with_value_equal_to_max"] is None:
                stage["input_with_value_equal_to_max"] = input_value


def _record_failure(
    accumulator: dict[str, Any],
    input_value: int,
    failure: ArithmeticFailure,
) -> None:
    accumulator["arithmetic_failure_count"] += 1
    if failure.kind == "overflow":
        accumulator["overflow_count"] += 1
    elif failure.kind == "underflow":
        accumulator["underflow_count"] += 1
    else:
        accumulator["other_arithmetic_failure_count"] += 1
    if len(accumulator["failures"]) < 20:
        accumulator["failures"].append(
            {
                "input": input_value,
                "kind": failure.kind,
                "stage": failure.stage,
                "value": failure.value,
                "width": failure.width,
                "message": str(failure),
            }
        )


def _finalize_candidate(accumulator: dict[str, Any], domain_size: int) -> dict[str, object]:
    count = accumulator["phase_outputs_compared"]
    if count:
        with localcontext() as context:
            context.prec = 70
            rms_absolute = (
                accumulator["sum_squared_absolute_error"] / Decimal(count)
            ).sqrt()
            rms_relative = (
                accumulator["sum_squared_relative_error"] / Decimal(count)
            ).sqrt()
            rms_phase_difference = (
                accumulator["sum_squared_phase_difference"] / Decimal(count)
            ).sqrt()
    else:
        rms_absolute = rms_relative = rms_phase_difference = None

    max_absolute = accumulator["maximum_absolute_phase_error_turns"]
    max_relative = accumulator["maximum_relative_phase_error"]
    runtime = accumulator["runtime_seconds"]
    inputs = accumulator["evaluated_inputs"]
    return {
        "candidate_id": accumulator["candidate_id"],
        "candidate_configuration": accumulator["candidate_configuration"],
        "evaluated_inputs": inputs,
        "domain_coverage_complete": inputs == domain_size,
        "arithmetic_failure_count": accumulator["arithmetic_failure_count"],
        "overflow_count": accumulator["overflow_count"],
        "underflow_count": accumulator["underflow_count"],
        "other_arithmetic_failure_count": accumulator[
            "other_arithmetic_failure_count"
        ],
        "precision_outputs_compared": count,
        "precision_violation_count": accumulator["precision_violation_count"],
        "maximum_absolute_phase_error_turns": (
            str(max_absolute) if count else None
        ),
        "maximum_absolute_error_input": (
            accumulator["maximum_absolute_error_input"] if count else None
        ),
        "maximum_relative_phase_error": (
            str(max_relative) if count else None
        ),
        "maximum_relative_error_input": (
            accumulator["maximum_relative_error_input"] if count else None
        ),
        "rms_absolute_phase_error_turns": (
            str(rms_absolute) if rms_absolute is not None else None
        ),
        "rms_relative_phase_error": (
            str(rms_relative) if rms_relative is not None else None
        ),
        "intermediate_stage_mismatch_count": accumulator[
            "intermediate_mismatch_count"
        ],
        "inputs_with_intermediate_stage_mismatch": accumulator[
            "inputs_with_intermediate_mismatch"
        ],
        "stage_mismatch_counts": accumulator["stage_mismatch_counts"],
        "output_mismatch_count": accumulator["output_mismatch_count"],
        "maximum_absolute_output_numerator_difference_from_baseline": (
            accumulator["maximum_absolute_output_numerator_difference"]
        ),
        "worst_output_difference_input": accumulator[
            "worst_output_difference_input"
        ],
        "rms_phase_difference_from_baseline_turns": (
            str(rms_phase_difference)
            if rms_phase_difference is not None
            else None
        ),
        "narrowed_stage_extrema": accumulator["narrowed_stage_extrema"],
        "failures": accumulator["failures"],
        "runtime_seconds": str(runtime),
        "inputs_per_second": (
            str(Decimal(inputs) / runtime) if runtime else None
        ),
        "candidate_pass": (
            inputs == domain_size
            and count == domain_size
            and accumulator["arithmetic_failure_count"] == 0
            and accumulator["intermediate_mismatch_count"] == 0
            and accumulator["output_mismatch_count"] == 0
            and accumulator["precision_violation_count"] == 0
        ),
    }


def run_validation(
    *,
    minimum_input: int = OFFICIAL_INVSQRT_SPEC.minimum_input,
    maximum_input: int = OFFICIAL_INVSQRT_SPEC.maximum_input,
) -> dict[str, object]:
    """Run all three candidate pipelines over an inclusive valid-domain range."""
    spec = OFFICIAL_INVSQRT_SPEC
    if type(minimum_input) is not int or type(maximum_input) is not int:
        raise ValueError("Domain endpoints must be integers")
    if not spec.minimum_input <= minimum_input <= maximum_input <= spec.maximum_input:
        raise ValueError("Validation range must be an inclusive subset of contract domain")
    if minimum_input != spec.minimum_input or maximum_input != spec.maximum_input:
        raise ValueError(
            "INVSQRT-004 accepts only the complete documented input domain"
        )
    root = _repository_root()
    source_hashes = _source_hashes(root)
    for name, expected in P002_SOURCE_HASHES.items():
        if source_hashes[name] != expected:
            raise RuntimeError(f"Preflight source hash changed: {name}")
    domain_size = maximum_input - minimum_input + 1
    accumulators = {
        candidate.candidate_id: _candidate_accumulator(candidate.candidate_id)
        for candidate in WIDTH_CANDIDATES
    }
    baseline_runtime = Decimal(0)
    baseline_stage_mismatches = 0
    baseline_phase_errors = {
        "maximum_absolute_phase_error_turns": Decimal(-1),
        "maximum_absolute_error_input": None,
        "maximum_relative_phase_error": Decimal(-1),
        "maximum_relative_error_input": None,
        "precision_violation_count": 0,
        "sum_squared_absolute_error": Decimal(0),
        "sum_squared_relative_error": Decimal(0),
    }
    all_started = perf_counter()

    for input_value in valid_domain_inputs():
        baseline_started = perf_counter()
        baseline = fixed_point_reference(input_value)
        baseline_runtime += Decimal(str(perf_counter() - baseline_started))
        baseline_values = _baseline_stage_values(baseline)
        if baseline_values["result_register"] != baseline.phase_turns_numerator:
            baseline_stage_mismatches += 1

        with localcontext() as context:
            context.prec = 70
            oracle = phase_turns_oracle(input_value, precision=70)
            baseline_phase = (
                Decimal(baseline.phase_turns_numerator)
                / Decimal(baseline.phase_turns_denominator)
            )
            baseline_absolute = abs(baseline_phase - oracle)
            baseline_relative = baseline_absolute / oracle
            baseline_phase_errors["sum_squared_absolute_error"] += (
                baseline_absolute ** 2
            )
            baseline_phase_errors["sum_squared_relative_error"] += (
                baseline_relative ** 2
            )
            if (
                baseline_absolute
                > baseline_phase_errors["maximum_absolute_phase_error_turns"]
            ):
                baseline_phase_errors["maximum_absolute_phase_error_turns"] = (
                    baseline_absolute
                )
                baseline_phase_errors["maximum_absolute_error_input"] = input_value
            if (
                baseline_relative
                > baseline_phase_errors["maximum_relative_phase_error"]
            ):
                baseline_phase_errors["maximum_relative_phase_error"] = (
                    baseline_relative
                )
                baseline_phase_errors["maximum_relative_error_input"] = input_value
            if baseline_relative > _PHASE_ERROR_LIMIT:
                baseline_phase_errors["precision_violation_count"] += 1

        for candidate in WIDTH_CANDIDATES:
            accumulator = accumulators[candidate.candidate_id]
            started = perf_counter()
            try:
                candidate_result = evaluate_reduced_width(
                    input_value,
                    candidate_by_id(candidate.candidate_id),
                )
            except ArithmeticFailure as failure:
                accumulator["runtime_seconds"] += Decimal(
                    str(perf_counter() - started)
                )
                accumulator["evaluated_inputs"] += 1
                _record_failure(accumulator, input_value, failure)
                continue
            accumulator["runtime_seconds"] += Decimal(
                str(perf_counter() - started)
            )
            accumulator["evaluated_inputs"] += 1
            _update_extrema(
                accumulator,
                input_value,
                candidate_result.narrowed_register_values,
            )
            candidate_values = _candidate_stage_values(candidate_result)
            stage_mismatches = [
                stage
                for stage in _STAGE_NAMES
                if candidate_values[stage] != baseline_values[stage]
            ]
            if stage_mismatches:
                accumulator["intermediate_mismatch_count"] += len(stage_mismatches)
                accumulator["inputs_with_intermediate_mismatch"] += 1
                for stage in stage_mismatches:
                    accumulator["stage_mismatch_counts"][stage] += 1

            difference = (
                candidate_result.phase_turns_numerator
                - baseline.phase_turns_numerator
            )
            if difference:
                accumulator["output_mismatch_count"] += 1
                if (
                    abs(difference)
                    > accumulator["maximum_absolute_output_numerator_difference"]
                ):
                    accumulator[
                        "maximum_absolute_output_numerator_difference"
                    ] = abs(difference)
                    accumulator["worst_output_difference_input"] = input_value
            with localcontext() as context:
                context.prec = 70
                actual = (
                    Decimal(candidate_result.phase_turns_numerator)
                    / Decimal(candidate_result.phase_turns_denominator)
                )
                absolute_error = abs(actual - oracle)
                relative_error = absolute_error / oracle
                accumulator["phase_outputs_compared"] += 1
                accumulator["sum_squared_absolute_error"] += absolute_error ** 2
                accumulator["sum_squared_relative_error"] += relative_error ** 2
                if (
                    absolute_error
                    > accumulator["maximum_absolute_phase_error_turns"]
                ):
                    accumulator["maximum_absolute_phase_error_turns"] = (
                        absolute_error
                    )
                    accumulator["maximum_absolute_error_input"] = input_value
                if (
                    relative_error
                    > accumulator["maximum_relative_phase_error"]
                ):
                    accumulator["maximum_relative_phase_error"] = relative_error
                    accumulator["maximum_relative_error_input"] = input_value
                if relative_error > _PHASE_ERROR_LIMIT:
                    accumulator["precision_violation_count"] += 1
                phase_difference = actual - baseline_phase
                accumulator["sum_squared_phase_difference"] += (
                    phase_difference ** 2
                )

    elapsed = perf_counter() - all_started
    for accumulator in accumulators.values():
        if accumulator["runtime_seconds"]:
            accumulator["inputs_per_second"] = (
                Decimal(accumulator["evaluated_inputs"])
                / accumulator["runtime_seconds"]
            )

    baseline_runtime_seconds = str(baseline_runtime)
    baseline_count = domain_size
    with localcontext() as context:
        context.prec = 70
        baseline_metrics = {
            "evaluated_inputs": baseline_count,
            "maximum_absolute_phase_error_turns": str(
                baseline_phase_errors["maximum_absolute_phase_error_turns"]
            ),
            "maximum_absolute_error_input": baseline_phase_errors[
                "maximum_absolute_error_input"
            ],
            "maximum_relative_phase_error": str(
                baseline_phase_errors["maximum_relative_phase_error"]
            ),
            "maximum_relative_error_input": baseline_phase_errors[
                "maximum_relative_error_input"
            ],
            "rms_absolute_phase_error_turns": str(
                (
                    baseline_phase_errors["sum_squared_absolute_error"]
                    / Decimal(baseline_count)
                ).sqrt()
            ),
            "rms_relative_phase_error": str(
                (
                    baseline_phase_errors["sum_squared_relative_error"]
                    / Decimal(baseline_count)
                ).sqrt()
            ),
            "precision_violation_count": baseline_phase_errors[
                "precision_violation_count"
            ],
            "precision_pass": (
                baseline_phase_errors["precision_violation_count"] == 0
            ),
            "intermediate_self_check_mismatch_count": baseline_stage_mismatches,
            "runtime_seconds": baseline_runtime_seconds,
            "inputs_per_second": str(
                Decimal(baseline_count) / baseline_runtime
            ) if baseline_runtime else None,
        }

    finalized = {
        candidate_id: _finalize_candidate(accumulator, domain_size)
        for candidate_id, accumulator in accumulators.items()
    }
    return {
        "schema_version": "1",
        "experiment_id": "INVSQRT-004-FULL-DOMAIN-VALIDATION-001",
        "validation_classification": "EXHAUSTIVE_COMPUTATIONAL_TESTING",
        "formal_mathematical_proof": False,
        "description": (
            "Every integer input in the inclusive contract domain was tested "
            "using the unchanged baseline and all three isolated "
            "reduced-width pipelines."
        ),
        "domain": {
            "minimum_inclusive": minimum_input,
            "maximum_inclusive": maximum_input,
            "representation": "integer input; not a fixed-point encoded input",
            "valid_input_count": domain_size,
            "zero_valid": False,
            "source": "src/invsqrt_opt/contract.py: InvSqrtSpecification and validate_input",
            "output": "phase numerator over 2^40; target phase beta/sqrt(x) turns",
        },
        "precision_contract": {
            "precision_bits": spec.precision_bits,
            "relative_error_limit": str(_PHASE_ERROR_LIMIT),
            "expression": (
                "abs(estimated_phase_turns - beta/sqrt(x)) / "
                "(beta/sqrt(x)) <= 2^-24"
            ),
            "beta": spec.beta,
            "oracle": "reference_math.phase_turns_oracle at 70 Decimal digits",
            "official_verifier_executed": False,
        },
        "metadata": {
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "pytest_version": _package_version("pytest"),
            "numpy_version": _package_version("numpy"),
            "baseline_algorithm_version": ALGORITHM_VERSION,
            "source_sha256": source_hashes,
            "p002_results_sha256": _sha256(root / P002_RESULT_PATH),
            "p003_results_sha256": _sha256(root / P003_RESULT_PATH),
            "command": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m "
                "invsqrt_opt.full_domain_validation"
            ),
            "seed": None,
            "coverage_strategy": (
                "Ascending exhaustive enumeration; no random sampling."
            ),
            "wall_clock_elapsed_seconds": elapsed,
        },
        "baseline": baseline_metrics,
        "candidates": finalized,
        "candidate_order": [candidate.candidate_id for candidate in WIDTH_CANDIDATES],
    }


def deterministic_content(document: Mapping[str, Any]) -> dict[str, Any]:
    """Remove measured runtime fields for repeat-run deterministic comparison."""
    normalized = json.loads(json.dumps(document))
    metadata = normalized.get("metadata", {})
    metadata.pop("wall_clock_elapsed_seconds", None)
    baseline = normalized.get("baseline", {})
    baseline.pop("runtime_seconds", None)
    baseline.pop("inputs_per_second", None)
    for candidate in normalized.get("candidates", {}).values():
        candidate.pop("runtime_seconds", None)
        candidate.pop("inputs_per_second", None)
    return normalized


def validate_result_document(document: Mapping[str, Any]) -> None:
    expected_minimum = OFFICIAL_INVSQRT_SPEC.minimum_input
    expected_maximum = OFFICIAL_INVSQRT_SPEC.maximum_input
    domain = document.get("domain")
    if not isinstance(domain, Mapping):
        raise ValueError("Result domain is missing")
    if (
        domain.get("minimum_inclusive") != expected_minimum
        or domain.get("maximum_inclusive") != expected_maximum
        or domain.get("valid_input_count") != expected_maximum - expected_minimum + 1
    ):
        raise ValueError("Result does not cover the complete documented domain")
    if document.get("validation_classification") != "EXHAUSTIVE_COMPUTATIONAL_TESTING":
        raise ValueError("Validation classification must be exhaustive testing")
    if document.get("formal_mathematical_proof") is not False:
        raise ValueError("Computational testing cannot be classified as formal proof")
    candidates = document.get("candidates")
    if not isinstance(candidates, Mapping):
        raise ValueError("Candidate results are missing")
    expected_ids = {candidate.candidate_id for candidate in WIDTH_CANDIDATES}
    if set(candidates) != expected_ids:
        raise ValueError("Candidate set does not match INVSQRT-003")
    domain_count = expected_maximum - expected_minimum + 1
    for candidate_id, result in candidates.items():
        if not isinstance(result, Mapping):
            raise ValueError(f"Candidate result malformed: {candidate_id}")
        if result.get("evaluated_inputs") != domain_count:
            raise ValueError(f"Incomplete candidate coverage: {candidate_id}")
        if result.get("precision_outputs_compared") != domain_count:
            raise ValueError(f"Incomplete precision coverage: {candidate_id}")
        extrema = result.get("narrowed_stage_extrema")
        if not isinstance(extrema, Mapping):
            raise ValueError(f"Missing stage extrema: {candidate_id}")
        for stage, values in extrema.items():
            if not isinstance(values, Mapping):
                raise ValueError(f"Malformed extrema for {candidate_id}.{stage}")
            observed_min = values.get("observed_minimum")
            observed_max = values.get("observed_maximum")
            representable_max = values.get("representable_maximum")
            if (
                type(observed_min) is not int
                or type(observed_max) is not int
                or observed_min < 0
                or observed_min > observed_max
                or observed_max > representable_max
            ):
                raise ValueError(f"Invalid extrema for {candidate_id}.{stage}")
        if result.get("candidate_pass") != (
            result.get("arithmetic_failure_count") == 0
            and result.get("intermediate_stage_mismatch_count") == 0
            and result.get("output_mismatch_count") == 0
            and result.get("precision_violation_count") == 0
        ):
            raise ValueError(f"Candidate disposition inconsistent: {candidate_id}")


def _main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=RESULT_PATH)
    args = parser.parse_args()
    result = run_validation()
    validate_result_document(result)
    output = args.output
    if not output.is_absolute():
        output = _repository_root() / output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"baseline": result["baseline"], "candidates": result["candidates"]}, indent=2, sort_keys=True))
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
