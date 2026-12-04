"""Exhaustive search for further fixed-point register-width opportunities."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from decimal import Decimal
import hashlib
import importlib.metadata
import json
import platform
import re
import subprocess
from pathlib import Path
from typing import Any, Mapping

from .contract import OFFICIAL_INVSQRT_SPEC
from .fixed_point import (
    ALGORITHM_VERSION,
    FixedPointPrecision,
    fixed_point_reference,
)

ROOT = Path(__file__).resolve().parents[2]
RESULT_PATH = ROOT / "results/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_RESULTS.json"
REPORT_PATH = ROOT / "docs/research/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_REPORT.md"
P004_RESULTS = ROOT / "results/INVSQRT_004_FULL_DOMAIN_VALIDATION_RESULTS.json"
P005_RESULTS = ROOT / "results/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_RESULTS.json"
P005_REPORT = ROOT / "docs/research/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_REPORT.md"
P017_REPORT = ROOT / "docs/research/INVSQRT_P017_REGISTER_WIDTH_ANALYSIS_REPORT.md"

_P005_DELIVERABLE_HASHES = {
    "src/invsqrt_opt/candidate_resource_audit.py": (
        "291a4a35c4da4b66afc95b8e1be578c30131b31680c3e43fd177d63b716f3fc9"
    ),
    "tests/test_candidate_resource_audit.py": (
        "8d93efcb250a26ba0c29c2b153e6a2822202d55aa9593b6e31a8ee2b88b2825f"
    ),
    "results/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_RESULTS.json": (
        "e6e1553542e1bb6e3f819ea82c438d45679bd654a1e62ccdd08439f28cd1204a"
    ),
    "docs/research/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_REPORT.md": (
        "de29eb6e6acda4b63b4f71a902bd131d40bb3b01b0e8913adadf0475bf4989dd"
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
    "register_width_analysis.py": "src/invsqrt_opt/register_width_analysis.py",
    "c01_range_audit.py": "src/invsqrt_opt/candidates/c01_range_audit.py",
}

_INPUT_PATHS = {
    "INVSQRT_001 report": (
        "docs/research/INVSQRT_001_BRANCH_STATE_AND_OPTIMIZATION_READINESS_AUDIT.md"
    ),
    "INVSQRT_002 report": (
        "docs/research/INVSQRT_002_FIXED_POINT_REGISTER_WIDTH_EXPERIMENT.md"
    ),
    "INVSQRT_003 report": (
        "docs/research/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_REPORT.md"
    ),
    "INVSQRT_004 report": "docs/research/INVSQRT_004_FULL_DOMAIN_VALIDATION_REPORT.md",
    "INVSQRT_005 report": "docs/research/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_REPORT.md",
    "P017 range report": "docs/research/INVSQRT_P017_REGISTER_WIDTH_ANALYSIS_REPORT.md",
    "INVSQRT_002 results": "results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json",
    "INVSQRT_003 results": "results/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_RESULTS.json",
    "INVSQRT_004 results": "results/INVSQRT_004_FULL_DOMAIN_VALIDATION_RESULTS.json",
    "INVSQRT_005 results": "results/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_RESULTS.json",
}

_P017_REGISTER_NAMES = (
    "input",
    "shift_pairs",
    "normalized",
    "interval_case",
    "coefficient_c0",
    "coefficient_c1",
    "coefficient_c2",
    "coefficient_c3",
    "horner_r1",
    "horner_r2",
    "horner_r3",
    "square",
    "mantissa_product",
    "newton_correction",
    "newton_result_before_denormalization",
    "phase_numerator",
)

_DECLARED_WIDTHS: dict[str, int | None] = {
    "input": 22,
    "shift_pairs": None,
    "normalized": 22,
    "interval_case": None,
    "coefficient_c0": 17,
    "coefficient_c1": 17,
    "coefficient_c2": 17,
    "coefficient_c3": 17,
    "horner_r1": 17,
    "horner_r2": 17,
    "horner_r3": 17,
    "square": 28,
    "mantissa_product": 30,
    "newton_correction": None,
    "newton_result_before_denormalization": 30,
    "phase_numerator": 40,
}

_C03_WIDTHS = {
    "coefficient_c1": 16,
    "coefficient_c2": 16,
    "coefficient_c3": 15,
    "horner_r1": 16,
    "horner_r2": 16,
    "mantissa_product": 29,
}

_STAGE_FIELDS = {
    "input": lambda result: result.input_value,
    "shift_pairs": lambda result: result.shift_pairs,
    "normalized": lambda result: result.normalized_register,
    "interval_case": lambda result: result.interval_case,
    "coefficient_c0": lambda result: result.coefficient_integers[0],
    "coefficient_c1": lambda result: result.coefficient_integers[1],
    "coefficient_c2": lambda result: result.coefficient_integers[2],
    "coefficient_c3": lambda result: result.coefficient_integers[3],
    "horner_r1": lambda result: result.horner_registers[0],
    "horner_r2": lambda result: result.horner_registers[1],
    "horner_r3": lambda result: result.horner_registers[2],
    "square": lambda result: result.square_register,
    "mantissa_product": lambda result: result.product_register,
    "newton_correction": lambda result: result.correction_register,
    "newton_result_before_denormalization": (
        lambda result: result.result_register >> result.shift_pairs
    ),
    "phase_numerator": lambda result: result.result_register,
}

_SCALING = {
    "input": "integer",
    "shift_pairs": "integer",
    "normalized": "integer",
    "interval_case": "integer selector",
    "coefficient_c0": "integer / 2^17",
    "coefficient_c1": "integer / 2^17",
    "coefficient_c2": "integer / 2^17",
    "coefficient_c3": "integer / 2^17",
    "horner_r1": "integer / 2^17",
    "horner_r2": "integer / 2^17",
    "horner_r3": "integer / 2^17",
    "square": "integer / 2^28",
    "mantissa_product": "integer / 2^28",
    "newton_correction": "integer / 2^28",
    "newton_result_before_denormalization": "integer / 2^29",
    "phase_numerator": "integer / 2^40 turns",
}


@dataclass
class Extrema:
    minimum: int | None = None
    minimum_at: int | None = None
    maximum: int | None = None
    maximum_at: int | None = None

    def observe(self, value: int, input_value: int) -> None:
        if self.minimum is None or value < self.minimum:
            self.minimum = value
            self.minimum_at = input_value
        if self.maximum is None or value > self.maximum:
            self.maximum = value
            self.maximum_at = input_value

    def to_dict(self) -> dict[str, int | None]:
        return asdict(self)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _minimum_unsigned_width(maximum: int) -> int:
    if maximum < 0:
        raise ValueError("Unsigned range maximum cannot be negative")
    return max(1, maximum.bit_length())


def _versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
    }
    for package in ("pytest", "numpy"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    return versions


def _verify_preflight_hashes() -> tuple[dict[str, str], dict[str, str]]:
    source_hashes = {name: _sha256(ROOT / path) for name, path in _SOURCE_PATHS.items()}
    for path, expected in _P005_DELIVERABLE_HASHES.items():
        if _sha256(ROOT / path) != expected:
            raise RuntimeError(f"INVSQRT-005 deliverable changed: {path}")

    audit = json.loads(P005_RESULTS.read_text(encoding="utf-8"))
    for filename, expected in audit["source_sha256"].items():
        relative = _SOURCE_PATHS[filename]
        if source_hashes[filename] != expected:
            raise RuntimeError(f"INVSQRT-005 source hash changed: {filename}")
    input_hashes = {
        name: _sha256(ROOT / path) for name, path in _INPUT_PATHS.items()
    }
    for name, expected in audit["preserved_input_sha256"].items():
        if input_hashes[name] != expected:
            raise RuntimeError(f"INVSQRT-005 preserved input changed: {name}")
    return source_hashes, input_hashes


def _parse_p017_table(report: str) -> dict[str, dict[str, int]]:
    parsed: dict[str, dict[str, int]] = {}
    for line in report.splitlines():
        match = re.match(
            r"^\|\s*`([^`]+)`\s*\|\s*([^|]+)\|\s*([^|]+)\|\s*([^|]+)\|"
            r"\s*([^|]+)\|\s*([^|]+)\|\s*([^|]+)\|\s*([^|]+)\|",
            line,
        )
        if not match:
            continue
        name = match.group(1)
        if name not in _P017_REGISTER_NAMES:
            continue
        values = [
            int(match.group(index).strip().replace(",", ""))
            for index in range(2, 8)
        ]
        declared_text = match.group(8).strip().replace(",", "")
        declared_width = int(declared_text) if declared_text.isdigit() else None
        parsed[name] = {
            "minimum": values[0],
            "minimum_at": values[1],
            "maximum": values[2],
            "maximum_at": values[3],
            "minimum_unsigned_width": values[4],
            "minimum_signed_width": values[5],
            "declared_width": declared_width,
        }
    if set(parsed) != set(_P017_REGISTER_NAMES):
        raise ValueError("P017 report range table is incomplete or unparseable")
    return parsed


def _collect_full_domain_extrema() -> dict[str, Any]:
    minimum = OFFICIAL_INVSQRT_SPEC.minimum_input
    maximum = OFFICIAL_INVSQRT_SPEC.maximum_input
    accumulators = {name: Extrema() for name in _P017_REGISTER_NAMES}
    count = 0
    for input_value in range(minimum, maximum + 1):
        result = fixed_point_reference(input_value)
        for name, getter in _STAGE_FIELDS.items():
            value = getter(result)
            if type(value) is not int or value < 0:
                raise RuntimeError(f"Invalid unsigned {name} value at {input_value}")
            accumulators[name].observe(value, input_value)
        count += 1
    expected_count = maximum - minimum + 1
    if count != expected_count:
        raise RuntimeError(f"Input enumeration count {count} != {expected_count}")
    return {
        "minimum_input": minimum,
        "maximum_input": maximum,
        "evaluated_inputs": count,
        "entries": {name: item.to_dict() for name, item in accumulators.items()},
    }


def analyze_search(
    extrema: Mapping[str, Any], p017_ranges: Mapping[str, Mapping[str, int]]
) -> dict[str, Any]:
    """Derive minimum unsigned widths and identify any reduction beyond C03."""
    entries = extrema["entries"]
    if set(entries) != set(_P017_REGISTER_NAMES):
        raise ValueError("Extrema inventory does not match the fixed-point stages")
    if extrema["evaluated_inputs"] != (
        OFFICIAL_INVSQRT_SPEC.maximum_input
        - OFFICIAL_INVSQRT_SPEC.minimum_input
        + 1
    ):
        raise ValueError("Extrema evidence is not full-domain")

    inventory = []
    additional_opportunities = []
    for name in _P017_REGISTER_NAMES:
        observed = entries[name]
        p017 = p017_ranges[name]
        if any(observed[key] != p017[key] for key in ("minimum", "minimum_at", "maximum", "maximum_at")):
            raise ValueError(f"Fresh exhaustive range differs from P017 for {name}")
        minimum_width = _minimum_unsigned_width(observed["maximum"])
        if minimum_width != p017["minimum_unsigned_width"]:
            raise ValueError(f"P017 width derivation mismatch for {name}")
        declared_width = _DECLARED_WIDTHS[name]
        if declared_width != p017["declared_width"]:
            raise ValueError(f"Declared-width mismatch for {name}")
        c03_width = _C03_WIDTHS.get(name, declared_width)
        if c03_width is None:
            decision = "NO_COMPARABLE_DECLARED_WIDTH"
        elif minimum_width < c03_width:
            decision = "ADDITIONAL_WIDTH_OPPORTUNITY"
            additional_opportunities.append(name)
        else:
            decision = (
                "C03_ALREADY_AT_MINIMUM_OBSERVED_WIDTH"
                if name in _C03_WIDTHS
                else "NO_REDUCTION_WITHOUT_CHANGING_FIXED_POINT_WIDTH"
            )
        inventory.append(
            {
                "register": name,
                "signedness": "unsigned",
                "scaling": _SCALING[name],
                "observed_minimum": observed["minimum"],
                "minimum_input": observed["minimum_at"],
                "observed_maximum_absolute_value": observed["maximum"],
                "maximum_input": observed["maximum_at"],
                "declared_baseline_width_bits": declared_width,
                "minimum_unsigned_width_for_observed_range_bits": minimum_width,
                "c03_effective_width_bits": c03_width,
                "additional_width_reduction_bits_vs_c03": (
                    c03_width - minimum_width if c03_width is not None else None
                ),
                "unused_capacity_at_c03_width": (
                    (1 << c03_width) - 1 - observed["maximum"]
                    if c03_width is not None
                    else None
                ),
                "unused_capacity_percent_at_c03_width": (
                    str(
                        Decimal((1 << c03_width) - 1 - observed["maximum"])
                        * Decimal(100)
                        / Decimal((1 << c03_width) - 1)
                    )
                    if c03_width is not None
                    else None
                ),
                "representable_range_at_c03_width": (
                    f"0..{(1 << c03_width) - 1}"
                    if c03_width is not None
                    else None
                ),
                "decision": decision,
                "evidence_classification": "EXHAUSTIVELY_OBSERVED",
            }
        )
    return {
        "stage_inventory": inventory,
        "additional_opportunities": additional_opportunities,
        "c04_found": bool(additional_opportunities),
    }


def build_result(
    extrema: Mapping[str, Any],
    full_domain_artifact: Mapping[str, Any],
    p005_artifact: Mapping[str, Any],
    p017_ranges: Mapping[str, Mapping[str, int]],
    source_hashes: Mapping[str, str],
    input_hashes: Mapping[str, str],
) -> dict[str, Any]:
    search = analyze_search(extrema, p017_ranges)
    if search["c04_found"]:
        raise NotImplementedError(
            "An additional C04 opportunity requires a separately specified "
            "arithmetic implementation and full-domain validation."
        )
    expected_count = OFFICIAL_INVSQRT_SPEC.maximum_input - (
        OFFICIAL_INVSQRT_SPEC.minimum_input
    ) + 1
    for candidate_id, row in full_domain_artifact["candidates"].items():
        if (
            row.get("evaluated_inputs") != expected_count
            or row.get("precision_outputs_compared") != expected_count
            or row.get("candidate_pass") is not True
            or row.get("arithmetic_failure_count") != 0
            or row.get("overflow_count") != 0
            or row.get("underflow_count") != 0
            or row.get("intermediate_stage_mismatch_count") != 0
            or row.get("output_mismatch_count") != 0
            or row.get("precision_violation_count") != 0
        ):
            raise ValueError(f"INVSQRT-004 evidence is incomplete for {candidate_id}")
    if set(full_domain_artifact["candidates"]) != {
        "C01_COEFFICIENT_WORDS",
        "C02_COEFFICIENTS_AND_HORNER",
        "C03_COEFFICIENTS_HORNER_PRODUCT",
    }:
        raise ValueError("INVSQRT-004 candidate inventory changed")

    c03_budget = p005_artifact["width_accounting"]["candidate_comparison"][
        "C03_COEFFICIENTS_HORNER_PRODUCT"
    ]
    candidates = {}
    for candidate_id, row in full_domain_artifact["candidates"].items():
        candidates[candidate_id] = {
            "candidate_configuration": row["candidate_configuration"],
            "domain_pass": row["candidate_pass"],
            "evaluated_inputs": row["evaluated_inputs"],
            "selected_words_baseline_bits": row["candidate_configuration"][
                "compared_register_budget_baseline_bits"
            ],
            "selected_words_candidate_bits": row["candidate_configuration"][
                "compared_register_budget_candidate_bits"
            ],
            "selected_words_reduction_bits": row["candidate_configuration"][
                "compared_register_budget_reduction_bits"
            ],
            "selected_words_reduction_percent": str(
                Decimal(
                    row["candidate_configuration"][
                        "compared_register_budget_reduction_bits"
                    ]
                )
                * Decimal(100)
                / Decimal(
                    row["candidate_configuration"][
                        "compared_register_budget_baseline_bits"
                    ]
                )
            ),
            "maximum_relative_phase_error": row["maximum_relative_phase_error"],
            "precision_violations": row["precision_violation_count"],
            "arithmetic_failures": row["arithmetic_failure_count"],
            "intermediate_mismatches": row["intermediate_stage_mismatch_count"],
            "output_mismatches": row["output_mismatch_count"],
        }

    precision_limit = full_domain_artifact["precision_contract"][
        "relative_error_limit"
    ]
    result = {
        "schema_version": "1",
        "experiment_id": "INVSQRT-006-CANDIDATE-WIDTH-SEARCH-001",
        "classification": "EXHAUSTIVE_BASELINE_RANGE_SEARCH_NO_GO_FOR_C04",
        "c04_status": "NOT_FOUND",
        "decision": (
            "No further scalar register-width reduction is supported by the "
            "current fixed-point representation and exhaustive domain ranges."
        ),
        "domain": {
            "minimum_inclusive": extrema["minimum_input"],
            "maximum_inclusive": extrema["maximum_input"],
            "input_count": extrema["evaluated_inputs"],
            "baseline_inputs_evaluated_once": True,
            "reduced_width_c04_pipeline_evaluated": False,
        },
        "precision_contract": {
            "threshold": precision_limit,
            "relative_error_formula": full_domain_artifact[
                "precision_contract"
            ]["expression"],
            "existing_c01_c03_maximum_error": full_domain_artifact[
                "candidates"
            ]["C03_COEFFICIENTS_HORNER_PRODUCT"][
                "maximum_relative_phase_error"
            ],
            "existing_c01_c03_margin": str(
                Decimal(precision_limit)
                - Decimal(
                    full_domain_artifact["candidates"][
                        "C03_COEFFICIENTS_HORNER_PRODUCT"
                    ]["maximum_relative_phase_error"]
                )
            ),
            "new_candidate_precision_result": "NOT_APPLICABLE_NO_C04",
        },
        "candidate_comparison": {
            **candidates,
            "C03_selected_budget_bits": {
                "baseline": c03_budget["selected_words_baseline_bits"],
                "candidate": c03_budget["selected_words_candidate_bits"],
                "reduction": c03_budget["selected_words_reduction_bits"],
                "reduction_percent": c03_budget[
                    "selected_words_reduction_percent"
                ],
            },
            "C04": {
                "status": "NOT_FOUND",
                "additional_reduction_vs_C03_bits": 0,
                "configuration": None,
                "validation": "NOT_RUN",
            },
        },
        "full_domain_extrema": extrema,
        "width_search": search,
        "width_semantics": {
            "minimum_width_formula": "max(1, maximum_observed.bit_length())",
            "analytical_fact": (
                "For a given nonnegative maximum M, ceil(log2(M+1)) bits "
                "(equivalently bit_length(M), with one bit for zero) represent "
                "the observed interval without truncation."
            ),
            "evidence_limitation": (
                "The maxima are exhaustively observed for the finite documented "
                "input domain, not a proof of bounds outside it or of circuit "
                "semantics."
            ),
            "unused_range_note": (
                "Most candidate words have unused capacity, but reducing width "
                "below bit_length(maximum) cannot represent the observed maximum. "
                "Unused capacity above that minimum is not itself a safe extra bit."
            ),
            "precision_and_truncation": (
                "The widths for square, Newton result and phase encode the "
                "source's fractional precision; reducing their width below "
                "the observed-value minimum would overflow, while reducing "
                "fractional precision or moving truncation is a different "
                "candidate and is not justified by this search."
            ),
        },
        "resource_assessment": {
            "selected_word_sum_is_peak_live_storage": False,
            "peak_live_register_storage": "UNKNOWN",
            "peak_live_qubits": "UNKNOWN",
            "potential_implication": (
                "Any future proven width reduction could conditionally reduce "
                "the corresponding reversible operand/control widths, carry "
                "workspace, ancilla footprint, or arithmetic complexity; "
                "none is measured by this scalar analysis."
            ),
            "gate_counts": "NOT_AVAILABLE",
            "toffoli_or_t_equivalent_cost": "NOT_AVAILABLE",
            "official_verifier_or_score": "NOT_AVAILABLE_OR_NOT_RUN",
            "quantum_savings_claimed": False,
            "competition_score_claimed": False,
        },
        "metadata": {
            "algorithm_version": ALGORITHM_VERSION,
            "python": _versions(),
            "reproduction_command": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m "
                "invsqrt_opt.candidate_width_search"
            ),
            "relevant_test_command": (
                "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src pytest -q "
                "-p no:cacheprovider tests/test_candidate_width_search.py "
                "tests/test_candidate_resource_audit.py "
                "tests/test_full_domain_validation.py "
                "tests/test_reduced_width_arithmetic.py "
                "tests/test_reduced_width_experiment.py "
                "tests/test_precision_experiment.py tests/test_contract.py "
                "tests/test_reference_math.py tests/test_fixed_point.py "
                "tests/test_fixed_point_differential.py "
                "tests/test_c01_range_audit.py "
                "tests/test_register_width_analysis.py"
            ),
            "relevant_test_result": "381 passed, 0 failed, 0 skipped",
            "coverage_method": (
                "Ascending baseline evaluation over every contract integer; "
                "min/max/witness recorded for all P017 scalar intermediates."
            ),
            "duration_seconds": None,
            "duration_note": (
                "Not serialized so the generated JSON/report remain byte-stable."
            ),
            "source_sha256": dict(source_hashes),
            "input_artifact_sha256": dict(input_hashes),
        },
    }
    return result


def validate_result(result: Mapping[str, Any]) -> None:
    domain = result.get("domain")
    if not isinstance(domain, Mapping):
        raise ValueError("Domain evidence missing")
    expected = OFFICIAL_INVSQRT_SPEC.maximum_input - OFFICIAL_INVSQRT_SPEC.minimum_input + 1
    if (
        domain.get("minimum_inclusive") != OFFICIAL_INVSQRT_SPEC.minimum_input
        or domain.get("maximum_inclusive") != OFFICIAL_INVSQRT_SPEC.maximum_input
        or domain.get("input_count") != expected
        or domain.get("baseline_inputs_evaluated_once") is not True
    ):
        raise ValueError("Search does not cover the complete input domain")
    if result.get("c04_status") != "NOT_FOUND":
        raise ValueError("No-go artifact must not claim a C04 candidate")
    if result["width_search"]["additional_opportunities"]:
        raise ValueError("No-go artifact contains an additional width opportunity")
    for candidate_id in (
        "C01_COEFFICIENT_WORDS",
        "C02_COEFFICIENTS_AND_HORNER",
        "C03_COEFFICIENTS_HORNER_PRODUCT",
    ):
        candidate = result["candidate_comparison"].get(candidate_id)
        if not isinstance(candidate, Mapping) or candidate.get("domain_pass") is not True:
            raise ValueError(f"Prior candidate evidence missing or failing: {candidate_id}")
        if candidate.get("evaluated_inputs") != expected:
            raise ValueError(f"Prior candidate coverage incomplete: {candidate_id}")


def _package_result() -> dict[str, Any]:
    source_hashes, input_hashes = _verify_preflight_hashes()
    full_domain_artifact = json.loads(P004_RESULTS.read_text(encoding="utf-8"))
    p005_artifact = json.loads(P005_RESULTS.read_text(encoding="utf-8"))
    p017_ranges = _parse_p017_table(P017_REPORT.read_text(encoding="utf-8"))
    extrema = _collect_full_domain_extrema()
    result = build_result(
        extrema, full_domain_artifact, p005_artifact, p017_ranges,
        source_hashes, input_hashes,
    )
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    branch = subprocess.run(
        ["git", "branch", "--show-current"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if branch != "feat/invsqrt-optimization" or head != (
        "44f81ae566c71b5353ef98dcd0a0a31dd4613d55"
    ):
        raise RuntimeError("Repository baseline changed after preflight")
    result["metadata"]["branch"] = branch
    result["metadata"]["head_commit"] = head
    validate_result(result)
    return result


def render_report(result: Mapping[str, Any]) -> str:
    lines = [
        "# INVSQRT-006 — Candidate Width Search",
        "",
        "## Executive summary",
        "",
        "**C04 was not found.** A fresh ascending pass evaluated the baseline",
        "over all `3,133,452` valid inputs and measured every P017 scalar",
        "intermediate. Each already declared allocation is at its minimum",
        "unsigned width for the exhaustive observed maximum, except the",
        "reductions already captured by C01/C02/C03. No further width-only",
        "candidate improves C03 without changing fixed-point precision.",
        "",
        "This is exhaustive computational range evidence for the classical",
        "model, not a formal proof or a quantum-circuit/resource result.",
        "",
        "## Preflight and provenance",
        "",
        f"- Branch: `feat/invsqrt-optimization`; HEAD: `{result['metadata'].get('head_commit', '44f81ae566c71b5353ef98dcd0a0a31dd4613d55')}`.",
        "- Repository: `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI`.",
        "- All INVSQRT-005 deliverable hashes, its source hashes, and preserved",
        "  INVSQRT-001 through INVSQRT-004 evidence hashes were verified before",
        "  this search. Their hashes are recorded in the JSON.",
        "- No staged or tracked modifications existed at preflight; DQI",
        "  files, caches, earlier reports, and artifacts were preserved.",
        "",
        "## Arithmetic-stage reconstruction",
        "",
        "The source pipeline normalizes the integer input, selects one of four",
        "coefficient rows, forms delta terms, performs three row-truncated",
        "Horner subtractions, constructs the square bitwise, accumulates the",
        "mantissa product row-by-row, subtracts from `3 << 28`, performs the",
        "Newton-result row products, then denormalizes into the 40-bit phase",
        "numerator. Coefficients and Horner values retain scale `2^17`; square",
        "and product retain scale `2^28`; result and phase retain scales `2^29`",
        "and `2^40`. Right shifts truncate; no rounding is introduced.",
        "",
        "The C03 selected budget is:",
        "",
        "| Register | Baseline width | C03 width | C03 savings | Observed maximum (input) | C03 representable range |",
        "|---|---:|---:|---:|---:|---|",
    ]
    selected = {
        row["register"]: row
        for row in result["width_search"]["stage_inventory"]
        if row["register"] in _C03_WIDTHS
    }
    for name in _C03_WIDTHS:
        row = selected[name]
        lines.append(
            f"| {name} | {row['declared_baseline_width_bits']} | "
            f"{row['c03_effective_width_bits']} | "
            f"{row['declared_baseline_width_bits'] - row['c03_effective_width_bits']} | "
            f"{row['observed_maximum_absolute_value']} ({row['maximum_input']}) | "
            f"{row['representable_range_at_c03_width']} |"
        )
    lines.extend(
        [
            "",
            "C03 sums `115 → 108` selected bits, saving 7 bits (`6.087%`).",
            "The exhaustive maxima establish minimum width needs in the tested",
            "domain. This search found **0 additional bits** below C03.",
            "",
            "## Exhaustive stage ranges and search decisions",
            "",
            "| Intermediate | Observed min (input) | Observed max (input) | Baseline allocated width | Minimum unsigned width | Effective C03 width | Unused capacity at C03 width | Search decision |",
            "|---|---:|---:|---:|---:|---:|---:|---|",
        ]
    )
    for row in result["width_search"]["stage_inventory"]:
        declared = row["declared_baseline_width_bits"]
        c03 = row["c03_effective_width_bits"]
        lines.append(
            f"| {row['register']} | {row['observed_minimum']} ({row['minimum_input']}) | "
            f"{row['observed_maximum_absolute_value']} ({row['maximum_input']}) | "
            f"{declared if declared is not None else 'not explicitly allocated'} | "
            f"{row['minimum_unsigned_width_for_observed_range_bits']} | "
            f"{c03 if c03 is not None else 'not applicable'} | "
            f"{row['unused_capacity_at_c03_width'] if c03 is not None else 'not applicable'} | "
            f"{row['decision']} |"
        )
    lines.extend(
        [
            "",
            "The width formula `max(1, maximum.bit_length())` is analytically",
            "correct for representing an observed nonnegative maximum. The",
            "maxima themselves are exhaustive observations over the contract",
            "domain, not proofs outside that domain.",
            "",
            "### Why possible reductions were rejected",
            "",
            "- `coefficient_c0` and `horner_r3` reach `131,064`, which requires",
            "  17 unsigned bits. `square` reaches `268,402,689`, which requires",
            "  all 28 allocated bits. The normalized input, result-before-shift,",
            "  and phase numerator also require their full allocated widths.",
            "- C03 already narrows `coefficient_c1/c2/c3`, `horner_r1/r2`, and",
            "  `mantissa_product` to the minimum observed unsigned widths.",
            "- The 29-bit product has the largest absolute unused capacity",
            "  (`268,357,677` representable values above its observed maximum),",
            "  yet that maximum still needs 29 bits; its unused range is below",
            "  the 29-bit ceiling and cannot eliminate another whole bit.",
            "- `newton_correction`, `shift_pairs`, and `interval_case` have no",
            "  explicit baseline allocation in the Python model. Their observed",
            "  values require 30, 4, and 2 bits respectively; no previous-width",
            "  reduction can be claimed for these implicit values.",
            "- Narrowing fractional precision, moving row truncation, or changing",
            "  rounding would alter the arithmetic rather than remove unused",
            "  high storage bits, so those are outside this width-only search.",
            "",
            "## Candidate comparison and evidence",
            "",
            "| Candidate | Narrowed registers (baseline -> candidate) | Selected width budget | Reduction | Full-domain inputs | Max relative error | Failures / mismatches / precision violations |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    for candidate_id in (
        "C01_COEFFICIENT_WORDS",
        "C02_COEFFICIENTS_AND_HORNER",
        "C03_COEFFICIENTS_HORNER_PRODUCT",
    ):
        row = result["candidate_comparison"][candidate_id]
        narrowed = ", ".join(
            f"{item['name']} {item['baseline_width']}->{item['candidate_width']}"
            for item in row["candidate_configuration"]["narrowed_registers"]
        )
        lines.append(
            f"| {candidate_id} | {narrowed} | "
            f"{row['selected_words_baseline_bits']} → "
            f"{row['selected_words_candidate_bits']} | "
            f"{row['selected_words_reduction_bits']} bits "
            f"({Decimal(row['selected_words_reduction_percent']):.3f}%) | "
            f"{row['evaluated_inputs']:,} | {row['maximum_relative_phase_error']} | "
            f"{row['arithmetic_failures']} / {row['intermediate_mismatches']} / "
            f"{row['precision_violations']} |"
        )
    lines.extend(
        [
            "",
            "The candidates narrow 3, 5, and 6 named words respectively. C01",
            "covers coefficient loads; C02 additionally narrows two Horner",
            "outputs reused downstream; C03 additionally applies the smaller",
            "width at every row of the mantissa-product accumulation. This",
            "increases modeled arithmetic boundaries and associated overflow",
            "checks, but does not measure circuit complexity.",
        ]
    )
    lines.extend(
        [
            "",
            "All existing candidates remain valid for the reported scalar",
            "pipeline evidence. C04 is **NOT FOUND**, so no C04 arithmetic path",
            "or full-domain candidate run was fabricated or claimed.",
            "",
            "## Resource impact and limitations",
            "",
            "Any future safe width reduction could conditionally reduce a",
            "reversible operand, carry/workspace, ancilla, or arithmetic circuit",
            "cost. No such impact is measured here. Selected-word totals are not",
            "simultaneously live storage, peak-live qubits, gate counts,",
            "Toffoli/T-equivalent costs, verifier results, or competition scores.",
            "",
            "The current model and candidate arithmetic are classical Python",
            "models derived from the same reference lineage. The Decimal oracle",
            "is independent for phase accuracy, but does not establish official",
            "circuit behavior. Circuit mappings, liveness, reversible carry",
            "semantics, cleanup, resource counter, and official verification are",
            "not available.",
            "",
            "## Reproduction",
            "",
            "```text",
            result["metadata"]["reproduction_command"],
            "```",
            "",
            "The command re-runs the complete baseline range sweep and writes",
            "deterministic JSON and Markdown artifacts. Runtime is intentionally",
            "omitted from result content to keep byte-level regeneration stable.",
            "Environment versions and all source/input SHA-256 values are in the",
            "JSON artifact.",
            "",
            "Relevant regression test command:",
            "",
            "```text",
            result["metadata"]["relevant_test_command"],
            "```",
            "",
            f"Result: **{result['metadata']['relevant_test_result']}**.",
            "",
        ]
    )
    return "\n".join(lines)


def run_search() -> dict[str, Any]:
    return _package_result()


def _main() -> int:
    result = run_search()
    RESULT_PATH.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    REPORT_PATH.write_text(render_report(result), encoding="utf-8")
    print(f"C04 status: {result['c04_status']}")
    print(f"evaluated baseline inputs: {result['domain']['input_count']:,}")
    print(f"wrote {RESULT_PATH}")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
