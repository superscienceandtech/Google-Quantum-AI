"""Classical storage-width experiments for the fixed-point INVSQRT model.

The candidates preserve the baseline arithmetic and scale. They test whether
selected nonnegative intermediate values fit in fewer storage bits; they do
not model a circuit or alter the default fixed-point implementation.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from decimal import Decimal, localcontext
import hashlib
import importlib.metadata
import json
import platform
import random
from pathlib import Path
from typing import Any, Iterable, Mapping

from .candidates.c01_range_audit import _critical_boundary_inputs
from .contract import OFFICIAL_INVSQRT_SPEC
from .fixed_point import (
    ALGORITHM_VERSION,
    FixedPointPrecision,
    FixedPointResult,
    fixed_point_reference,
)
from .reference_math import boundary_inputs, phase_turns_oracle

DEFAULT_SEED = 20_261_203
DEFAULT_REPRESENTATIVE_COUNT = 256
SCHEMA_VERSION = "1"
RESULT_PATH = Path("results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json")
_PHASE_ERROR_LIMIT = Decimal(1) / (
    1 << OFFICIAL_INVSQRT_SPEC.precision_bits
)


@dataclass(frozen=True)
class RegisterWidth:
    name: str
    baseline_width: int
    candidate_width: int
    fractional_bits: int
    scale: str
    rationale: str

    def __post_init__(self) -> None:
        if not self.name or not self.scale or not self.rationale:
            raise ValueError("Register width metadata must be non-empty")
        for field_name in ("baseline_width", "candidate_width", "fractional_bits"):
            value = getattr(self, field_name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{field_name} must be a positive integer")
        if self.candidate_width >= self.baseline_width:
            raise ValueError("Candidate width must be narrower than baseline width")
        if self.fractional_bits > self.baseline_width:
            raise ValueError("fractional_bits cannot exceed baseline_width")

    @property
    def width_reduction(self) -> int:
        return self.baseline_width - self.candidate_width

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "baseline_width": self.baseline_width,
            "candidate_width": self.candidate_width,
            "width_reduction": self.width_reduction,
            "signedness": "unsigned",
            "fractional_bits": self.fractional_bits,
            "scale": self.scale,
            "rationale": self.rationale,
        }


@dataclass(frozen=True)
class WidthCandidate:
    candidate_id: str
    description: str
    narrowed_registers: tuple[RegisterWidth, ...]

    def __post_init__(self) -> None:
        if not self.candidate_id.strip() or not self.description.strip():
            raise ValueError("Candidate identity and description are required")
        if not self.narrowed_registers:
            raise ValueError("A width candidate must narrow at least one register")
        names = [entry.name for entry in self.narrowed_registers]
        if len(set(names)) != len(names):
            raise ValueError("Candidate register names must be unique")

    @property
    def total_baseline_width(self) -> int:
        return sum(entry.baseline_width for entry in self.narrowed_registers)

    @property
    def total_candidate_width(self) -> int:
        return sum(entry.candidate_width for entry in self.narrowed_registers)

    @property
    def total_width_reduction(self) -> int:
        return self.total_baseline_width - self.total_candidate_width

    def to_dict(self) -> dict[str, object]:
        return {
            "candidate_id": self.candidate_id,
            "description": self.description,
            "narrowed_registers": [
                entry.to_dict() for entry in self.narrowed_registers
            ],
            "compared_register_budget_baseline_bits": self.total_baseline_width,
            "compared_register_budget_candidate_bits": self.total_candidate_width,
            "compared_register_budget_reduction_bits": self.total_width_reduction,
            "budget_scope": (
                "sum of selected scalar words only; not a circuit qubit count"
            ),
        }


def _width(
    name: str,
    candidate_width: int,
    fractional_bits: int,
    scale: str,
    rationale: str,
) -> RegisterWidth:
    baseline_widths = {
        "coefficient_c1": 17,
        "coefficient_c2": 17,
        "coefficient_c3": 17,
        "horner_r1": 17,
        "horner_r2": 17,
        "mantissa_product": 30,
    }
    return RegisterWidth(
        name=name,
        baseline_width=baseline_widths[name],
        candidate_width=candidate_width,
        fractional_bits=fractional_bits,
        scale=scale,
        rationale=rationale,
    )


_COEFFICIENT_WIDTHS = (
    _width(
        "coefficient_c1", 16, 17, "integer / 2^17",
        "P017 maximum 65,025 fits in 16 unsigned bits.",
    ),
    _width(
        "coefficient_c2", 16, 17, "integer / 2^17",
        "P017 maximum 43,596 fits in 16 unsigned bits.",
    ),
    _width(
        "coefficient_c3", 15, 17, "integer / 2^17",
        "P017 maximum 19,499 fits in 15 unsigned bits.",
    ),
)
_HORNER_WIDTHS = (
    _width(
        "horner_r1", 16, 17, "integer / 2^17",
        "P017 maximum 43,596 fits in 16 unsigned bits.",
    ),
    _width(
        "horner_r2", 16, 17, "integer / 2^17",
        "P017 maximum 65,025 fits in 16 unsigned bits.",
    ),
)
_PRODUCT_WIDTH = _width(
    "mantissa_product",
    29,
    28,
    "integer / 2^28",
    "P017 maximum 268,513,234 fits in 29 unsigned bits; baseline word is 30 bits.",
)

WIDTH_CANDIDATES = (
    WidthCandidate(
        "C01_COEFFICIENT_WORDS",
        "Elide P017-observed leading zero bits in c1, c2, and c3 words.",
        _COEFFICIENT_WIDTHS,
    ),
    WidthCandidate(
        "C02_COEFFICIENTS_AND_HORNER",
        "C01 plus narrower first and second Horner result words.",
        _COEFFICIENT_WIDTHS + _HORNER_WIDTHS,
    ),
    WidthCandidate(
        "C03_COEFFICIENTS_HORNER_PRODUCT",
        "C02 plus a 29-bit mantissa-product word retaining 28 fractional bits.",
        _COEFFICIENT_WIDTHS + _HORNER_WIDTHS + (_PRODUCT_WIDTH,),
    ),
)


def _result_registers(result: FixedPointResult) -> dict[str, int]:
    return {
        "coefficient_c1": result.coefficient_integers[1],
        "coefficient_c2": result.coefficient_integers[2],
        "coefficient_c3": result.coefficient_integers[3],
        "horner_r1": result.horner_registers[0],
        "horner_r2": result.horner_registers[1],
        "mantissa_product": result.product_register,
    }


def _pack_unsigned(value: int, width: int) -> tuple[int, bool, bool]:
    mask = (1 << width) - 1
    packed = value & mask
    overflow = value >= 1 << width
    underflow = value > 0 and packed == 0 and not overflow
    return packed, overflow, underflow


def _phase_errors(numerator: int, denominator: int, input_value: int) -> tuple[Decimal, Decimal]:
    with localcontext() as context:
        context.prec = 70
        expected = phase_turns_oracle(input_value, precision=70)
        actual = Decimal(numerator) / Decimal(denominator)
        absolute_error = abs(actual - expected)
        relative_error = absolute_error / expected
        return absolute_error, relative_error


def _accuracy_summary(samples: list[dict[str, Any]], output_key: str) -> dict[str, object]:
    errors: list[tuple[int, Decimal, Decimal]] = []
    for sample in samples:
        numerator = sample[output_key]
        if numerator is None:
            continue
        absolute_error, relative_error = _phase_errors(
            numerator,
            sample["phase_denominator"],
            sample["input"],
        )
        errors.append((sample["input"], absolute_error, relative_error))
    if not errors:
        return {
            "evaluated_outputs": 0,
            "maximum_absolute_error_turns": None,
            "maximum_absolute_error_input": None,
            "maximum_relative_error": None,
            "maximum_relative_error_input": None,
            "rms_absolute_error_turns": None,
            "rms_relative_error": None,
            "precision_pass": False,
        }
    maximum_absolute = max(errors, key=lambda item: item[1])
    maximum_relative = max(errors, key=lambda item: item[2])
    with localcontext() as context:
        context.prec = 70
        rms_absolute = (
            sum((item[1] ** 2 for item in errors), Decimal(0))
            / Decimal(len(errors))
        ).sqrt()
        rms_relative = (
            sum((item[2] ** 2 for item in errors), Decimal(0))
            / Decimal(len(errors))
        ).sqrt()
    maximum_relative_value = maximum_relative[2]
    return {
        "evaluated_outputs": len(errors),
        "maximum_absolute_error_turns": str(maximum_absolute[1]),
        "maximum_absolute_error_input": maximum_absolute[0],
        "maximum_relative_error": str(maximum_relative_value),
        "maximum_relative_error_input": maximum_relative[0],
        "rms_absolute_error_turns": str(rms_absolute),
        "rms_relative_error": str(rms_relative),
        "precision_limit_relative": str(_PHASE_ERROR_LIMIT),
        "precision_pass": maximum_relative_value <= _PHASE_ERROR_LIMIT,
    }


def build_input_corpus(
    *,
    seed: int = DEFAULT_SEED,
    representative_count: int = DEFAULT_REPRESENTATIVE_COUNT,
) -> tuple[tuple[int, tuple[str, ...]], ...]:
    """Build sorted, deterministic boundary/interior/difficult-input coverage."""
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    if (
        type(representative_count) is not int
        or representative_count < 1
    ):
        raise ValueError("representative_count must be a positive integer")
    minimum = OFFICIAL_INVSQRT_SPEC.minimum_input
    maximum = OFFICIAL_INVSQRT_SPEC.maximum_input
    reasons: dict[int, set[str]] = {}

    def add(values: Iterable[int], reason: str) -> None:
        for value in values:
            if minimum <= value <= maximum:
                reasons.setdefault(value, set()).add(reason)

    add((minimum + offset for offset in range(8)), "lower_domain_boundary")
    add((maximum - offset for offset in range(8)), "upper_domain_boundary")
    add(boundary_inputs(), "normalization_or_polynomial_boundary")
    add(_critical_boundary_inputs(OFFICIAL_INVSQRT_SPEC.np), "c01_critical_boundary")
    add(
        (
            1,
            3,
            4_094,
            16_382,
            49_063,
            65_534,
            65_535,
            1_048_575,
            1_048_576,
            2_588_411,
            3_012_415,
            3_133_452,
        ),
        "p017_or_numerically_difficult_witness",
    )
    existing = set(reasons)
    eligible = [
        value
        for value in range(minimum + 1, maximum)
        if value not in existing
    ]
    rng = random.Random(seed)
    add(rng.sample(eligible, representative_count), "seeded_interior")
    return tuple(
        (value, tuple(sorted(value_reasons)))
        for value, value_reasons in sorted(reasons.items())
    )


def _candidate_check(
    result: FixedPointResult,
    candidate: WidthCandidate,
) -> dict[str, object]:
    baseline_registers = _result_registers(result)
    encoded: dict[str, int] = {}
    overflow_registers: list[str] = []
    underflow_registers: list[str] = []
    for width in candidate.narrowed_registers:
        value = baseline_registers[width.name]
        packed, overflow, underflow = _pack_unsigned(value, width.candidate_width)
        encoded[width.name] = packed
        if overflow:
            overflow_registers.append(width.name)
        if underflow:
            underflow_registers.append(width.name)

    fits = not overflow_registers and not underflow_registers
    return {
        "candidate_output_numerator": (
            result.result_register if fits else None
        ),
        "encoded_register_values": encoded,
        "overflow_registers": overflow_registers,
        "underflow_registers": underflow_registers,
        "width_pass": fits,
    }


def _source_hash(relative_path: str) -> str:
    path = Path(__file__).resolve().parents[2] / relative_path
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def run_experiment(
    *,
    seed: int = DEFAULT_SEED,
    representative_count: int = DEFAULT_REPRESENTATIVE_COUNT,
) -> dict[str, object]:
    corpus = build_input_corpus(seed=seed, representative_count=representative_count)
    raw_samples: list[dict[str, object]] = []
    for input_value, reasons in corpus:
        result = fixed_point_reference(input_value)
        denominator = result.phase_turns_denominator
        baseline_absolute, baseline_relative = _phase_errors(
            result.phase_turns_numerator,
            denominator,
            input_value,
        )
        candidates = {
            candidate.candidate_id: _candidate_check(result, candidate)
            for candidate in WIDTH_CANDIDATES
        }
        raw_samples.append(
            {
                "input": input_value,
                "input_reasons": list(reasons),
                "oracle_phase_turns": str(
                    phase_turns_oracle(input_value, precision=70)
                ),
                "phase_denominator": denominator,
                "baseline_output_numerator": result.phase_turns_numerator,
                "baseline_absolute_error_turns": str(baseline_absolute),
                "baseline_relative_error": str(baseline_relative),
                "candidate_results": candidates,
            }
        )

    baseline_samples = [
        {
            "input": sample["input"],
            "phase_denominator": sample["phase_denominator"],
            "output": sample["baseline_output_numerator"],
        }
        for sample in raw_samples
    ]
    baseline_accuracy = _accuracy_summary(baseline_samples, "output")
    candidate_summaries: dict[str, object] = {}
    for candidate in WIDTH_CANDIDATES:
        candidate_samples = [
            {
                "input": sample["input"],
                "phase_denominator": sample["phase_denominator"],
                "output": sample["candidate_results"][candidate.candidate_id][
                    "candidate_output_numerator"
                ],
            }
            for sample in raw_samples
        ]
        accuracy = _accuracy_summary(candidate_samples, "output")
        overflow_count = sum(
            len(sample["candidate_results"][candidate.candidate_id]["overflow_registers"])
            for sample in raw_samples
        )
        underflow_count = sum(
            len(sample["candidate_results"][candidate.candidate_id]["underflow_registers"])
            for sample in raw_samples
        )
        width_pass = overflow_count == 0 and underflow_count == 0
        candidate_summaries[candidate.candidate_id] = {
            **accuracy,
            "overflow_count": overflow_count,
            "underflow_count": underflow_count,
            "width_pass": width_pass,
            "candidate_pass": width_pass and bool(accuracy["precision_pass"]),
            "candidate_configuration": candidate.to_dict(),
        }

    document: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "experiment_id": "INVSQRT-002-FIXED-POINT-WIDTH-001",
        "hypothesis": (
            "P017-observed leading zero bits can be omitted from selected "
            "unsigned scalar storage words without changing their integer "
            "values or the final fixed-point phase output."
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
            "numpy_version": _package_version("numpy"),
            "pytest_version": _package_version("pytest"),
            "random_seed": seed,
            "seeded_interior_count": representative_count,
            "corpus_count": len(corpus),
            "corpus_full_domain": False,
            "reproduction_command": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m "
                "invsqrt_opt.precision_experiment --seed "
                f"{seed} --representative-count {representative_count}"
            ),
            "source_sha256": {
                "fixed_point.py": _source_hash("src/invsqrt_opt/fixed_point.py"),
                "reference_math.py": _source_hash("src/invsqrt_opt/reference_math.py"),
                "register_width_analysis.py": _source_hash(
                    "src/invsqrt_opt/register_width_analysis.py"
                ),
                "c01_range_audit.py": _source_hash(
                    "src/invsqrt_opt/candidates/c01_range_audit.py"
                ),
                "precision_experiment.py": _source_hash(
                    "src/invsqrt_opt/precision_experiment.py"
                ),
            },
        },
        "precision_contract": {
            "precision_bits": OFFICIAL_INVSQRT_SPEC.precision_bits,
            "description": OFFICIAL_INVSQRT_SPEC.phase_tolerance_description,
            "comparison_used": (
                "abs(estimated_phase_turns - beta/sqrt(x)) / "
                "(beta/sqrt(x)) <= 2^-precision_bits"
            ),
            "relative_limit": str(_PHASE_ERROR_LIMIT),
            "oracle": "reference_math.phase_turns_oracle at 70 Decimal digits",
            "official_verifier_executed": False,
        },
        "corpus": [
            {"input": value, "reasons": list(reasons)}
            for value, reasons in corpus
        ],
        "candidate_configurations": [
            candidate.to_dict() for candidate in WIDTH_CANDIDATES
        ],
        "summary": {
            "baseline": {
                **baseline_accuracy,
                "overflow_count": 0,
                "underflow_count": sum(
                    sample["baseline_output_numerator"] == 0
                    for sample in raw_samples
                ),
            },
            "candidates": candidate_summaries,
        },
        "raw_results": raw_samples,
    }
    validate_result_document(document)
    return document


def validate_result_document(document: Mapping[str, Any]) -> None:
    if document.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported experiment result schema")
    corpus = document.get("corpus")
    raw_results = document.get("raw_results")
    if not isinstance(corpus, list) or not isinstance(raw_results, list):
        raise ValueError("Experiment document requires corpus and raw results")
    corpus_inputs = [entry.get("input") for entry in corpus]
    raw_inputs = [entry.get("input") for entry in raw_results]
    if corpus_inputs != sorted(set(corpus_inputs)) or raw_inputs != corpus_inputs:
        raise ValueError("Corpus and raw result input ordering is inconsistent")
    summary = document.get("summary")
    if not isinstance(summary, Mapping):
        raise ValueError("Experiment summary is missing")
    baseline = summary.get("baseline")
    candidates = summary.get("candidates")
    if not isinstance(baseline, Mapping) or not isinstance(candidates, Mapping):
        raise ValueError("Baseline or candidate summary is malformed")

    baseline_samples = []
    for sample in raw_results:
        numerator = sample.get("baseline_output_numerator")
        denominator = sample.get("phase_denominator")
        if type(numerator) is not int or type(denominator) is not int or denominator <= 0:
            raise ValueError("Raw baseline phase output is invalid")
        baseline_samples.append(
            {"input": sample["input"], "phase_denominator": denominator, "output": numerator}
        )
    _validate_accuracy_summary(baseline, baseline_samples, "output")

    for candidate_id, candidate_summary in candidates.items():
        if not isinstance(candidate_summary, Mapping):
            raise ValueError(f"Candidate summary is malformed: {candidate_id}")
        candidate_samples = []
        overflow_count = underflow_count = 0
        for sample in raw_results:
            result = sample.get("candidate_results", {}).get(candidate_id)
            if not isinstance(result, Mapping):
                raise ValueError(f"Missing candidate result {candidate_id}")
            overflow_count += len(result.get("overflow_registers", ()))
            underflow_count += len(result.get("underflow_registers", ()))
            output = result.get("candidate_output_numerator")
            if not result.get("overflow_registers") and not result.get("underflow_registers"):
                if output != sample["baseline_output_numerator"]:
                    raise ValueError(
                        f"Candidate output differs from baseline for {candidate_id}"
                    )
            elif output is not None:
                raise ValueError("Width-failing candidates cannot publish an output")
            candidate_samples.append(
                {
                    "input": sample["input"],
                    "phase_denominator": sample["phase_denominator"],
                    "output": output,
                }
            )
        _validate_accuracy_summary(candidate_summary, candidate_samples, "output")
        if candidate_summary.get("overflow_count") != overflow_count:
            raise ValueError(f"Overflow count mismatch for {candidate_id}")
        if candidate_summary.get("underflow_count") != underflow_count:
            raise ValueError(f"Underflow count mismatch for {candidate_id}")
        expected_width_pass = overflow_count == 0 and underflow_count == 0
        if candidate_summary.get("width_pass") != expected_width_pass:
            raise ValueError(f"Width status mismatch for {candidate_id}")
        if candidate_summary.get("candidate_pass") != (
            expected_width_pass and candidate_summary.get("precision_pass") is True
        ):
            raise ValueError(f"Candidate pass status mismatch for {candidate_id}")


def _validate_accuracy_summary(
    summary: Mapping[str, Any],
    samples: list[dict[str, Any]],
    output_key: str,
) -> None:
    expected = _accuracy_summary(samples, output_key)
    for key, value in expected.items():
        if summary.get(key) != value:
            raise ValueError(f"Accuracy summary does not match raw samples: {key}")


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
        output = Path(__file__).resolve().parents[2] / output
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
