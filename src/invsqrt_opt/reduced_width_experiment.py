"""Deterministic differential experiment for genuine reduced-width arithmetic."""

from __future__ import annotations

import argparse
from decimal import Decimal, localcontext
import hashlib
import importlib.metadata
import json
import platform
from pathlib import Path
from typing import Any, Mapping

from .contract import OFFICIAL_INVSQRT_SPEC
from .fixed_point import ALGORITHM_VERSION, FixedPointPrecision, fixed_point_reference
from .precision_experiment import (
    DEFAULT_REPRESENTATIVE_COUNT,
    DEFAULT_SEED,
    WIDTH_CANDIDATES,
    _PHASE_ERROR_LIMIT,
    build_input_corpus,
)
from .reduced_width_arithmetic import (
    ArithmeticFailure,
    candidate_by_id,
    evaluate_reduced_width,
)
from .reference_math import phase_turns_oracle

RESULT_PATH = Path("results/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_RESULTS.json")
P002_RESULTS_PATH = Path("results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json")
P002_SOURCE_HASHES = {
    "fixed_point.py": "f651488160143f8be71e8ac048ad55e64e4aa973fd859c2eca021e1a32ed6eb0",
    "reference_math.py": "0f803b0a7fbf11d2e4039e5dbc9e0f443dba3c2bf4c16512c9f2f4f94734a743",
    "register_width_analysis.py": "40f1cd0924778562182562f6a69dc69463783677627c50a59fbb3dbdfdb5dbfb",
    "c01_range_audit.py": "89b27ddb4b5a370a5ba947f1d5c0f551349e64f18ccdfcd51cdc2a958fffdf4b",
    "precision_experiment.py": "9dcbd07eb1ce94e0e74f12b611abc18b9840fb2f838e9c4e78822ac32e6b8f16",
}


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify_preflight_hashes(root: Path) -> dict[str, str]:
    paths = {
        "fixed_point.py": "src/invsqrt_opt/fixed_point.py",
        "reference_math.py": "src/invsqrt_opt/reference_math.py",
        "register_width_analysis.py": "src/invsqrt_opt/register_width_analysis.py",
        "c01_range_audit.py": "src/invsqrt_opt/candidates/c01_range_audit.py",
        "precision_experiment.py": "src/invsqrt_opt/precision_experiment.py",
    }
    actual = {name: _sha256(root / path) for name, path in paths.items()}
    mismatches = {
        name: (P002_SOURCE_HASHES[name], value)
        for name, value in actual.items()
        if P002_SOURCE_HASHES[name] != value
    }
    if mismatches:
        raise RuntimeError(f"INVSQRT-002 source hash mismatch: {mismatches}")
    return actual


def _load_p002_inputs(root: Path, seed: int, sample_count: int) -> list[dict[str, Any]]:
    source = json.loads((root / P002_RESULTS_PATH).read_text(encoding="utf-8"))
    if source["metadata"]["random_seed"] != seed:
        raise ValueError("Requested seed differs from the INVSQRT-002 corpus seed")
    if source["metadata"]["seeded_interior_count"] != sample_count:
        raise ValueError(
            "Requested sample count differs from the INVSQRT-002 corpus"
        )
    expected = [
        {"input": value, "reasons": list(reasons)}
        for value, reasons in build_input_corpus(
            seed=seed, representative_count=sample_count
        )
    ]
    if expected != source["corpus"]:
        raise ValueError("Reconstructed input corpus differs from INVSQRT-002")
    serialized_candidates = source["candidate_configurations"]
    expected_candidates = [item.to_dict() for item in WIDTH_CANDIDATES]
    if serialized_candidates != expected_candidates:
        raise ValueError("Candidate configurations differ from INVSQRT-002")
    return expected


def _phase_metrics(
    outputs: list[tuple[int, int, int]],
) -> dict[str, object]:
    if not outputs:
        return {
            "evaluated_outputs": 0,
            "maximum_absolute_phase_error_turns": None,
            "maximum_absolute_error_input": None,
            "maximum_relative_phase_error": None,
            "maximum_relative_error_input": None,
            "rms_absolute_phase_error_turns": None,
            "rms_relative_phase_error": None,
            "precision_limit_relative": str(_PHASE_ERROR_LIMIT),
            "precision_pass": False,
        }
    errors: list[tuple[int, Decimal, Decimal]] = []
    for input_value, numerator, denominator in outputs:
        with localcontext() as context:
            context.prec = 70
            expected = phase_turns_oracle(input_value, precision=70)
            actual = Decimal(numerator) / Decimal(denominator)
            absolute_error = abs(actual - expected)
            relative_error = absolute_error / expected
        errors.append((input_value, absolute_error, relative_error))

    max_absolute = max(errors, key=lambda entry: entry[1])
    max_relative = max(errors, key=lambda entry: entry[2])
    with localcontext() as context:
        context.prec = 70
        rms_absolute = (
            sum((entry[1] ** 2 for entry in errors), Decimal(0))
            / Decimal(len(errors))
        ).sqrt()
        rms_relative = (
            sum((entry[2] ** 2 for entry in errors), Decimal(0))
            / Decimal(len(errors))
        ).sqrt()
    return {
        "evaluated_outputs": len(outputs),
        "maximum_absolute_phase_error_turns": str(max_absolute[1]),
        "maximum_absolute_error_input": max_absolute[0],
        "maximum_relative_phase_error": str(max_relative[2]),
        "maximum_relative_error_input": max_relative[0],
        "rms_absolute_phase_error_turns": str(rms_absolute),
        "rms_relative_phase_error": str(rms_relative),
        "precision_limit_relative": str(_PHASE_ERROR_LIMIT),
        "precision_pass": max_relative[2] <= _PHASE_ERROR_LIMIT,
    }


def _candidate_summary(
    candidate_id: str,
    raw_results: list[dict[str, Any]],
) -> dict[str, object]:
    output_rows = [
        (
            row["input"],
            row["candidate_results"][candidate_id]["output_numerator"],
            row["phase_denominator"],
        )
        for row in raw_results
        if row["candidate_results"][candidate_id]["output_numerator"] is not None
    ]
    metrics = _phase_metrics(output_rows)
    candidate_rows = [
        row["candidate_results"][candidate_id] for row in raw_results
    ]
    failures = [row for row in candidate_rows if row["failure"] is not None]
    overflow_count = sum(row["failure_kind"] == "overflow" for row in candidate_rows)
    underflow_count = sum(row["failure_kind"] == "underflow" for row in candidate_rows)
    arithmetic_failure_count = sum(
        row["failure_kind"] == "arithmetic" for row in candidate_rows
    )
    differences = [
        (
            row["input"],
            row["candidate_results"][candidate_id]["output_numerator"]
            - row["baseline_output_numerator"],
        )
        for row in raw_results
        if row["candidate_results"][candidate_id]["output_numerator"] is not None
    ]
    max_difference = max(differences, key=lambda item: abs(item[1]), default=None)
    has_nonzero_difference = max_difference is not None and max_difference[1] != 0
    with localcontext() as context:
        context.prec = 70
        phase_denominator = 1 << FixedPointPrecision().output_bits(
            OFFICIAL_INVSQRT_SPEC.np
        )
        if differences:
            squared_differences = (
                (
                    Decimal(delta) / Decimal(phase_denominator)
                ) ** 2
                for _, delta in differences
            )
            rms_difference = (
                sum(squared_differences, Decimal(0))
                / Decimal(len(differences))
            ).sqrt()
        else:
            rms_difference = None
    return {
        **metrics,
        "arithmetic_failure_count": len(failures),
        "overflow_count": overflow_count,
        "underflow_count": underflow_count,
        "other_arithmetic_failure_count": arithmetic_failure_count,
        "failed_inputs": [
            {
                "input": row["input"],
                "kind": row["candidate_results"][candidate_id]["failure_kind"],
                "stage": row["candidate_results"][candidate_id]["failure_stage"],
                "message": row["candidate_results"][candidate_id]["failure"],
                "stage_mismatches": row["candidate_results"][candidate_id].get(
                    "stage_mismatches", []
                ),
            }
            for row in raw_results
            if row["candidate_results"][candidate_id]["failure"] is not None
        ],
        "maximum_absolute_output_numerator_difference_from_baseline": (
            abs(max_difference[1]) if max_difference else None
        ),
        "worst_output_difference_input": (
            max_difference[0] if has_nonzero_difference else None
        ),
        "inputs_with_output_difference": sum(delta != 0 for _, delta in differences),
        "rms_phase_difference_from_baseline_turns": (
            str(rms_difference) if rms_difference is not None else None
        ),
        "candidate_pass": (
            not failures and metrics["precision_pass"] is True
        ),
    }


def _intermediates(result: Any) -> dict[str, object]:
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


def _stage_mismatches(
    candidate_values: Mapping[str, object],
    baseline_values: Mapping[str, object],
) -> list[str]:
    return [
        key
        for key, baseline_value in baseline_values.items()
        if candidate_values.get(key) != baseline_value
    ]


def run_experiment(
    *,
    seed: int = DEFAULT_SEED,
    representative_count: int = DEFAULT_REPRESENTATIVE_COUNT,
) -> dict[str, object]:
    root = _repository_root()
    source_hashes = _verify_preflight_hashes(root)
    corpus = _load_p002_inputs(root, seed, representative_count)
    raw_results: list[dict[str, Any]] = []

    for entry in corpus:
        input_value = entry["input"]
        baseline = fixed_point_reference(input_value)
        oracle = phase_turns_oracle(input_value, precision=70)
        candidate_results: dict[str, dict[str, object]] = {}
        for candidate in WIDTH_CANDIDATES:
            try:
                result = evaluate_reduced_width(
                    input_value,
                    candidate_by_id(candidate.candidate_id),
                )
            except ArithmeticFailure as failure:
                candidate_results[candidate.candidate_id] = {
                    "output_numerator": None,
                    "failure_kind": failure.kind,
                    "failure_stage": failure.stage,
                    "failure": str(failure),
                    "narrowed_register_values": None,
                    "intermediates": None,
                    "stage_mismatches": [],
                }
            else:
                candidate_intermediates = _intermediates(result)
                baseline_intermediates = _intermediates(baseline)
                stage_mismatches = _stage_mismatches(
                    candidate_intermediates,
                    baseline_intermediates,
                )
                candidate_results[candidate.candidate_id] = {
                    "output_numerator": result.phase_turns_numerator,
                    "failure_kind": "arithmetic" if stage_mismatches else None,
                    "failure_stage": (
                        "stage_differential" if stage_mismatches else None
                    ),
                    "failure": (
                        "Candidate intermediate values differ from baseline: "
                        + ", ".join(stage_mismatches)
                        if stage_mismatches
                        else None
                    ),
                    "stage_mismatches": stage_mismatches,
                    "narrowed_register_values": [
                        {
                            "name": name,
                            "value": value,
                            "width": width,
                        }
                        for name, value, width in result.narrowed_register_values
                    ],
                    "intermediates": candidate_intermediates,
                }
        raw_results.append(
            {
                "input": input_value,
                "input_reasons": entry["reasons"],
                "oracle_phase_turns": str(oracle),
                "phase_denominator": baseline.phase_turns_denominator,
                "baseline_output_numerator": baseline.phase_turns_numerator,
                "baseline_intermediates": _intermediates(baseline),
                "candidate_results": candidate_results,
            }
        )

    baseline_outputs = [
        (
            row["input"],
            row["baseline_output_numerator"],
            row["phase_denominator"],
        )
        for row in raw_results
    ]
    candidate_summaries = {
        candidate.candidate_id: _candidate_summary(
            candidate.candidate_id, raw_results
        )
        for candidate in WIDTH_CANDIDATES
    }
    document: dict[str, object] = {
        "schema_version": "1",
        "experiment_id": "INVSQRT-003-REDUCED-WIDTH-ARITHMETIC-001",
        "description": (
            "Full scalar fixed-point pipeline independently executed using "
            "INVSQRT-002 candidate widths at selected arithmetic registers."
        ),
        "metadata": {
            "baseline_algorithm_version": ALGORITHM_VERSION,
            "baseline_precision": {
                "delta_bits": FixedPointPrecision().delta_bits,
                "coefficient_bits": FixedPointPrecision().coef_bits,
                "square_bits": FixedPointPrecision().square_bits,
                "product_fractional_bits": FixedPointPrecision().product_bits,
                "result_fractional_bits": FixedPointPrecision().result_bits,
                "phase_output_bits": FixedPointPrecision().output_bits(
                    OFFICIAL_INVSQRT_SPEC.np
                ),
            },
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "pytest_version": _package_version("pytest"),
            "numpy_version": _package_version("numpy"),
            "seed": seed,
            "seeded_interior_count": representative_count,
            "corpus_count": len(corpus),
            "corpus_full_domain": False,
            "p002_results_sha256": _sha256(root / P002_RESULTS_PATH),
            "source_sha256": {
                **source_hashes,
                "reduced_width_arithmetic.py": _sha256(
                    root / "src/invsqrt_opt/reduced_width_arithmetic.py"
                ),
                "reduced_width_experiment.py": _sha256(
                    root / "src/invsqrt_opt/reduced_width_experiment.py"
                ),
            },
            "reproduction_command": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m "
                "invsqrt_opt.reduced_width_experiment --seed "
                f"{seed} --representative-count {representative_count}"
            ),
        },
        "precision_contract": {
            "precision_bits": OFFICIAL_INVSQRT_SPEC.precision_bits,
            "description": OFFICIAL_INVSQRT_SPEC.phase_tolerance_description,
            "comparison": (
                "abs(estimated_phase_turns - beta/sqrt(x)) / "
                "(beta/sqrt(x)) <= 2^-precision_bits"
            ),
            "relative_limit": str(_PHASE_ERROR_LIMIT),
            "oracle": "reference_math.phase_turns_oracle at 70 Decimal digits",
            "official_verifier_executed": False,
        },
        "candidate_configurations": [
            candidate.to_dict() for candidate in WIDTH_CANDIDATES
        ],
        "summary": {
            "baseline": _phase_metrics(baseline_outputs),
            "candidates": candidate_summaries,
        },
        "raw_results": raw_results,
    }
    validate_result_document(document)
    return document


def validate_result_document(document: Mapping[str, Any]) -> None:
    if document.get("schema_version") != "1":
        raise ValueError("Unsupported reduced-width result schema")
    raw_results = document.get("raw_results")
    summary = document.get("summary")
    if not isinstance(raw_results, list) or not isinstance(summary, Mapping):
        raise ValueError("Result document is missing raw results or summary")
    inputs = [row.get("input") for row in raw_results]
    if inputs != sorted(set(inputs)):
        raise ValueError("Raw result inputs must be unique and sorted")
    metadata = document.get("metadata")
    if not isinstance(metadata, Mapping):
        raise ValueError("Experiment metadata is missing")
    expected_corpus = _load_p002_inputs(
        _repository_root(),
        metadata.get("seed"),
        metadata.get("seeded_interior_count"),
    )
    if [
        {"input": row.get("input"), "reasons": row.get("input_reasons")}
        for row in raw_results
    ] != expected_corpus:
        raise ValueError("Raw results do not match the INVSQRT-002 input corpus")
    baseline = summary.get("baseline")
    candidates = summary.get("candidates")
    if not isinstance(baseline, Mapping) or not isinstance(candidates, Mapping):
        raise ValueError("Result summaries are malformed")
    baseline_outputs = []
    for row in raw_results:
        if (
            row["baseline_intermediates"].get("result_register")
            != row["baseline_output_numerator"]
        ):
            raise ValueError("Baseline output does not match its intermediate trace")
        baseline_outputs.append(
            (
                row["input"],
                row["baseline_output_numerator"],
                row["phase_denominator"],
            )
        )
    if baseline != _phase_metrics(baseline_outputs):
        raise ValueError("Baseline metrics do not match raw results")
    expected_ids = {candidate.candidate_id for candidate in WIDTH_CANDIDATES}
    if set(candidates) != expected_ids:
        raise ValueError("Candidate summaries do not match configured candidates")
    if document.get("candidate_configurations") != [
        candidate.to_dict() for candidate in WIDTH_CANDIDATES
    ]:
        raise ValueError("Serialized candidate configurations are inconsistent")
    for candidate_id in expected_ids:
        expected = _candidate_summary(candidate_id, raw_results)
        if candidates[candidate_id] != expected:
            raise ValueError(f"Candidate summary mismatch for {candidate_id}")
        for row in raw_results:
            candidate_row = row["candidate_results"].get(candidate_id)
            if not isinstance(candidate_row, Mapping):
                raise ValueError(f"Missing raw candidate result for {candidate_id}")
            output = candidate_row.get("output_numerator")
            failure = candidate_row.get("failure")
            candidate_intermediates = candidate_row.get("intermediates")
            mismatches = (
                _stage_mismatches(
                    candidate_intermediates,
                    row["baseline_intermediates"],
                )
                if candidate_intermediates is not None
                else []
            )
            if candidate_row.get("stage_mismatches", []) != mismatches:
                raise ValueError("Candidate stage differential record is invalid")
            if output is None and failure is None:
                raise ValueError(
                    "A candidate input without output must include its failure"
                )
            if failure is not None and candidate_row.get("failure_kind") is None:
                raise ValueError("Candidate failure kind is missing")
            if output is not None and failure is None and mismatches:
                raise ValueError("Candidate stage mismatch was not reported")
            if output is not None and failure is not None and not mismatches:
                raise ValueError("Candidate failure lacks a stage mismatch")
            if output is not None and type(output) is not int:
                raise ValueError("Candidate output numerator must be an integer")
            if (
                output is not None
                and candidate_intermediates["result_register"] != output
            ):
                raise ValueError("Candidate output does not match its intermediate trace")


def _package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--representative-count",
        type=int,
        default=DEFAULT_REPRESENTATIVE_COUNT,
    )
    parser.add_argument("--output", type=Path, default=RESULT_PATH)
    args = parser.parse_args()
    document = run_experiment(
        seed=args.seed,
        representative_count=args.representative_count,
    )
    output = args.output
    if not output.is_absolute():
        output = _repository_root() / output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(document, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(document["summary"], indent=2, sort_keys=True))
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
