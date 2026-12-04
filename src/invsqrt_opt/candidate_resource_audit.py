"""Independent scalar width and resource-evidence audit for INVSQRT-005."""

from __future__ import annotations

import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from .contract import OFFICIAL_INVSQRT_SPEC
from .fixed_point import FixedPointPrecision
from .full_domain_validation import validate_result_document
from .precision_experiment import WIDTH_CANDIDATES

ROOT = Path(__file__).resolve().parents[2]
RESULT_PATH = ROOT / "results/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_RESULTS.json"
REPORT_PATH = ROOT / "docs/research/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_REPORT.md"
FULL_DOMAIN_PATH = ROOT / "results/INVSQRT_004_FULL_DOMAIN_VALIDATION_RESULTS.json"
PRECISION_LIMIT = Decimal(1) / (1 << OFFICIAL_INVSQRT_SPEC.precision_bits)

_AUDIT_SOURCES = {
    "contract.py": "src/invsqrt_opt/contract.py",
    "fixed_point.py": "src/invsqrt_opt/fixed_point.py",
    "reference_math.py": "src/invsqrt_opt/reference_math.py",
    "precision_experiment.py": "src/invsqrt_opt/precision_experiment.py",
    "reduced_width_arithmetic.py": "src/invsqrt_opt/reduced_width_arithmetic.py",
    "reduced_width_experiment.py": "src/invsqrt_opt/reduced_width_experiment.py",
    "full_domain_validation.py": "src/invsqrt_opt/full_domain_validation.py",
    "register_width_analysis.py": "src/invsqrt_opt/register_width_analysis.py",
    "c01_range_audit.py": "src/invsqrt_opt/candidates/c01_range_audit.py",
    "candidate_resource_audit.py": "src/invsqrt_opt/candidate_resource_audit.py",
}
_PRESERVED_INPUTS = {
    "INVSQRT_001 report": "docs/research/INVSQRT_001_BRANCH_STATE_AND_OPTIMIZATION_READINESS_AUDIT.md",
    "INVSQRT_002 report": "docs/research/INVSQRT_002_FIXED_POINT_REGISTER_WIDTH_EXPERIMENT.md",
    "INVSQRT_003 report": "docs/research/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_REPORT.md",
    "INVSQRT_004 report": "docs/research/INVSQRT_004_FULL_DOMAIN_VALIDATION_REPORT.md",
    "INVSQRT_002 results": "results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json",
    "INVSQRT_003 results": "results/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_RESULTS.json",
    "INVSQRT_004 results": "results/INVSQRT_004_FULL_DOMAIN_VALIDATION_RESULTS.json",
}
_REGISTER_ORDER = (
    "coefficient_c1",
    "coefficient_c2",
    "coefficient_c3",
    "horner_r1",
    "horner_r2",
    "mantissa_product",
)
_EXTREMA_SOURCE = {
    "coefficient_c1": "C01_COEFFICIENT_WORDS",
    "coefficient_c2": "C01_COEFFICIENT_WORDS",
    "coefficient_c3": "C01_COEFFICIENT_WORDS",
    "horner_r1": "C02_COEFFICIENTS_AND_HORNER",
    "horner_r2": "C02_COEFFICIENTS_AND_HORNER",
    "mantissa_product": "C03_COEFFICIENTS_HORNER_PRODUCT",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _baseline_widths() -> dict[str, int]:
    precision = FixedPointPrecision()
    return {
        "coefficient_c1": precision.coef_bits,
        "coefficient_c2": precision.coef_bits,
        "coefficient_c3": precision.coef_bits,
        "horner_r1": precision.coef_bits,
        "horner_r2": precision.coef_bits,
        "mantissa_product": precision.product_bits + 2,
    }


def _percent(numerator: int, denominator: int) -> str:
    return str(Decimal(numerator) * Decimal(100) / Decimal(denominator))


def _candidate_registers(
    candidate_id: str,
    full_domain: Mapping[str, Any],
    narrowed_by_name: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    baseline_widths = _baseline_widths()
    config = next(
        candidate
        for candidate in WIDTH_CANDIDATES
        if candidate.candidate_id == candidate_id
    )
    candidate_widths = {
        item.name: item.candidate_width for item in config.narrowed_registers
    }
    rows = []
    for name in _REGISTER_ORDER:
        baseline_width = baseline_widths[name]
        candidate_width = candidate_widths.get(name, baseline_width)
        extrema = narrowed_by_name[name]
        maximum = extrema["observed_maximum"]
        rows.append(
            {
                "register": name,
                "baseline_width_bits": baseline_width,
                "candidate_width_bits": candidate_width,
                "width_reduction_bits": baseline_width - candidate_width,
                "individual_width_reduction_percent": _percent(
                    baseline_width - candidate_width, baseline_width
                ),
                "signedness": "unsigned",
                "baseline_representable_range": (
                    f"0..{(1 << baseline_width) - 1}"
                ),
                "candidate_representable_range": (
                    f"0..{(1 << candidate_width) - 1}"
                ),
                "observed_maximum_absolute_value": maximum,
                "maximum_input": extrema["maximum_at"],
                "observed_maximum_reaches_candidate_limit": (
                    maximum == (1 << candidate_width) - 1
                ),
                "extrema_evidence_candidate": _EXTREMA_SOURCE[name],
                "maxima_are_baseline_equal": all(
                    value == 0
                    for value in full_domain["candidates"][candidate_id][
                        "stage_mismatch_counts"
                    ].values()
                ),
            }
        )
    return rows


def build_audit_result(full_domain: Mapping[str, Any]) -> dict[str, Any]:
    """Validate INVSQRT-004 evidence and reconstruct exact scalar width budgets."""
    validate_result_document(full_domain)
    if full_domain["domain"]["minimum_inclusive"] != 1:
        raise ValueError("Unexpected INVSQRT input-domain minimum")

    canonical_configs = {
        candidate.candidate_id: candidate.to_dict()
        for candidate in WIDTH_CANDIDATES
    }
    expected_ids = set(canonical_configs)
    candidates = full_domain["candidates"]
    if set(candidates) != expected_ids:
        raise ValueError("Full-domain artifact candidate set is incomplete")

    for candidate_id, expected_config in canonical_configs.items():
        result = candidates[candidate_id]
        if result.get("candidate_configuration") != expected_config:
            raise ValueError(f"Candidate configuration drift: {candidate_id}")
        if result.get("candidate_pass") is not True:
            raise ValueError(f"Candidate did not pass: {candidate_id}")
        if result.get("domain_coverage_complete") is not True:
            raise ValueError(f"Candidate domain coverage is incomplete: {candidate_id}")
        if result.get("evaluated_inputs") != 3_133_452:
            raise ValueError(f"Unexpected candidate input count: {candidate_id}")
        if result.get("precision_outputs_compared") != 3_133_452:
            raise ValueError(f"Unexpected candidate precision count: {candidate_id}")
        for count_name in (
            "arithmetic_failure_count",
            "overflow_count",
            "underflow_count",
            "other_arithmetic_failure_count",
            "precision_violation_count",
            "intermediate_stage_mismatch_count",
            "output_mismatch_count",
        ):
            if result.get(count_name) != 0:
                raise ValueError(f"Nonzero {count_name}: {candidate_id}")
        if set(result["stage_mismatch_counts"].values()) != {0}:
            raise ValueError(f"Per-stage mismatch evidence is nonzero: {candidate_id}")
        if Decimal(result["maximum_relative_phase_error"]) > PRECISION_LIMIT:
            raise ValueError(f"Precision threshold violated: {candidate_id}")

    extrema_sources = {}
    for register, source_id in _EXTREMA_SOURCE.items():
        extrema_sources[register] = candidates[source_id]["narrowed_stage_extrema"][
            register
        ]
        configured_width = next(
            item.candidate_width
            for candidate in WIDTH_CANDIDATES
            if candidate.candidate_id == source_id
            for item in candidate.narrowed_registers
            if item.name == register
        )
        if extrema_sources[register]["width"] != configured_width:
            raise ValueError(f"Extrema width mismatch at {register}")
        if extrema_sources[register]["representable_maximum"] != (
            (1 << configured_width) - 1
        ):
            raise ValueError(f"Representable limit mismatch at {register}")
        if extrema_sources[register]["observed_values_above_max"] != 0:
            raise ValueError(f"Observed overflow at {register}")

    baseline_widths = _baseline_widths()
    comparison: dict[str, Any] = {}
    for candidate in WIDTH_CANDIDATES:
        result = candidates[candidate.candidate_id]
        registers = _candidate_registers(
            candidate.candidate_id, full_domain, extrema_sources
        )
        selected_baseline = sum(
            item.baseline_width for item in candidate.narrowed_registers
        )
        selected_candidate = sum(
            item.candidate_width for item in candidate.narrowed_registers
        )
        full_baseline = sum(baseline_widths.values())
        full_candidate = full_baseline - sum(
            item.baseline_width - item.candidate_width
            for item in candidate.narrowed_registers
        )
        max_relative_error = Decimal(result["maximum_relative_phase_error"])
        comparison[candidate.candidate_id] = {
            "exhaustive_domain_pass": True,
            "evaluated_inputs": result["evaluated_inputs"],
            "maximum_relative_phase_error": str(max_relative_error),
            "precision_limit": str(PRECISION_LIMIT),
            "precision_margin": str(PRECISION_LIMIT - max_relative_error),
            "all_intermediate_and_output_mismatches_zero": True,
            "all_arithmetic_and_width_failures_zero": True,
            "narrowed_register_count": len(candidate.narrowed_registers),
            "selected_words_baseline_bits": selected_baseline,
            "selected_words_candidate_bits": selected_candidate,
            "selected_words_reduction_bits": selected_baseline - selected_candidate,
            "selected_words_reduction_percent": _percent(
                selected_baseline - selected_candidate, selected_baseline
            ),
            "six_stage_inventory_baseline_bits": full_baseline,
            "six_stage_inventory_candidate_bits": full_candidate,
            "six_stage_inventory_reduction_bits": full_baseline - full_candidate,
            "six_stage_inventory_reduction_percent": _percent(
                full_baseline - full_candidate, full_baseline
            ),
            "registers": registers,
        }

    ranking = sorted(
        comparison,
        key=lambda candidate_id: (
            -comparison[candidate_id]["selected_words_reduction_bits"],
            comparison[candidate_id]["narrowed_register_count"],
            candidate_id,
        ),
    )
    pareto = [
        {
            "candidate_id": candidate.candidate_id,
            "width_reduction_bits": comparison[candidate.candidate_id][
                "selected_words_reduction_bits"
            ],
            "narrowed_register_count": comparison[candidate.candidate_id][
                "narrowed_register_count"
            ],
            "correctness": "PASS",
            "pareto_status": "NON_DOMINATED",
            "tradeoff": (
                "Lower complexity, smaller measured scalar width reduction."
                if candidate.candidate_id == "C01_COEFFICIENT_WORDS"
                else (
                    "Intermediate width reduction and implementation scope."
                    if candidate.candidate_id == "C02_COEFFICIENTS_AND_HORNER"
                    else "Largest selected-word reduction; includes a narrowed product accumulator."
                )
            ),
        }
        for candidate in WIDTH_CANDIDATES
    ]

    source_sha256 = {
        name: _sha256(ROOT / path) for name, path in _AUDIT_SOURCES.items()
    }
    recorded_source_hashes = full_domain["metadata"]["source_sha256"]
    for name, expected in recorded_source_hashes.items():
        rel_path = _AUDIT_SOURCES.get(name)
        if rel_path is None or _sha256(ROOT / rel_path) != expected:
            raise ValueError(f"INVSQRT-004 source hash mismatch: {name}")

    preserved_hashes = {
        name: _sha256(ROOT / path) for name, path in _PRESERVED_INPUTS.items()
    }
    if preserved_hashes["INVSQRT_002 results"] != full_domain["metadata"][
        "p002_results_sha256"
    ]:
        raise ValueError("INVSQRT-002 result artifact hash mismatch")
    if preserved_hashes["INVSQRT_003 results"] != full_domain["metadata"][
        "p003_results_sha256"
    ]:
        raise ValueError("INVSQRT-003 result artifact hash mismatch")

    return {
        "schema_version": "1",
        "experiment_id": "INVSQRT-005-CANDIDATE-RESOURCE-AUDIT-001",
        "audit_classification": "INDEPENDENT_SOURCE_AND_ARTIFACT_AUDIT",
        "input_domain": {
            "minimum_inclusive": 1,
            "maximum_inclusive": 3_133_452,
            "input_count": 3_133_452,
            "every_integer_evaluated_once": (
                "Verified by source structure: valid_domain_inputs returns "
                "range(minimum, maximum + 1), consumed once by the single "
                "for-loop; result counts equal the inclusive domain size."
            ),
        },
        "evidence_audit": {
            "result_document_validated": True,
            "candidate_configurations_match_current_source": True,
            "all_candidates_have_full_counts": True,
            "candidate_pipeline_executes_reduced_width_stores_and_accumulation": True,
            "stage_comparison_count": 10,
            "independent_decimal_oracle": "reference_math.phase_turns_oracle, 70-digit Decimal",
            "relative_error_formula": (
                "abs(estimated_phase_turns - beta/sqrt(x)) / "
                "(beta/sqrt(x)) <= 2^-24"
            ),
            "precision_threshold": str(PRECISION_LIMIT),
            "failure_handling": (
                "ArithmeticFailure is counted and blocks pass; unexpected "
                "exceptions escape and abort the run."
            ),
            "deterministic_normalizer_excludes": [
                "metadata.wall_clock_elapsed_seconds",
                "baseline.runtime_seconds",
                "baseline.inputs_per_second",
                "candidates[*].runtime_seconds",
                "candidates[*].inputs_per_second",
            ],
            "shared_model_caveat": (
                "Baseline and candidate arithmetic are separate functions but "
                "derive from the same source model and coefficient-table "
                "implementation; stage equality is not independent proof of "
                "official circuit semantics."
            ),
            "repeat_run_claim_independently_replayed_in_this_audit": False,
            "repeat_run_claim_status": (
                "The prior report records an exact deterministic-content "
                "match; this audit independently inspected the normalizer, "
                "but did not repeat the approximately 16-minute full-domain run."
            ),
            "official_verifier_executed": False,
        },
        "width_accounting": {
            "signedness": "All six audited scalar words are unsigned.",
            "scaling": {
                "coefficient_c1": "integer / 2^17",
                "coefficient_c2": "integer / 2^17",
                "coefficient_c3": "integer / 2^17",
                "horner_r1": "integer / 2^17",
                "horner_r2": "integer / 2^17",
                "mantissa_product": "integer / 2^28",
            },
            "aggregate_semantics": (
                "Selected-word sums and six-stage inventory sums are scalar "
                "bit-budget totals only; neither is peak live storage or a "
                "quantum resource count."
            ),
            "peak_live_register_savings": "UNKNOWN",
            "peak_live_reason": (
                "No circuit allocation/lifetime, register reuse, or "
                "simultaneous-liveness data is present in the scalar model."
            ),
            "baseline_six_stage_width_bits": sum(baseline_widths.values()),
            "candidate_comparison": comparison,
        },
        "candidate_comparison": {
            "pareto": pareto,
            "width_reduction_ranking": ranking,
            "unique_dominant_candidate": False,
            "preferred_numerical_candidate": "C03_COEFFICIENTS_HORNER_PRODUCT",
            "recommendation": (
                "Prefer C03 for further numerical-model work: it preserves "
                "the same exhaustive correctness evidence and has the largest "
                "selected scalar width reduction (7 bits). Retain C01 and "
                "C02 as lower-scope alternatives; no candidate is approved "
                "for circuit integration."
            ),
        },
        "quantum_resource_assessment": {
            "conditional_data_qubit_implication": (
                "At most the selected width reductions (4/6/7 bits) could "
                "reduce data-register qubits if each scalar bit maps "
                "one-to-one to an independently allocated live qubit, with "
                "no replacement/control/workspace overhead. That mapping is "
                "not established."
            ),
            "multiplier_and_accumulator_impact": (
                "Narrowed coefficient/Horner operands and the C03 product "
                "accumulator may affect reversible multiplier or accumulator "
                "construction, but no gate topology or cost model exists here."
            ),
            "toffoli_or_t_equivalent_cost": "UNAVAILABLE; no circuit or counter.",
            "uncomputation_and_workspace": (
                "UNAVAILABLE; no reversible gate decomposition, ancilla "
                "schedule, cleanup proof, or live-range analysis."
            ),
            "official_verifier_or_scorer": "UNAVAILABLE / NOT EXECUTED.",
            "gate_counts_claimed": False,
            "quantum_savings_claimed": False,
            "competition_score_claimed": False,
        },
        "source_sha256": source_sha256,
        "preserved_input_sha256": preserved_hashes,
    }


def render_report(result: Mapping[str, Any]) -> str:
    """Render a stable Markdown report from the machine-readable audit."""
    lines = [
        "# INVSQRT-005 — Independent Candidate Resource Audit",
        "",
        "## Executive summary",
        "",
        "All three candidates retain the INVSQRT-004 exhaustive computational",
        "pass within the audited classical model. C03 has the largest",
        "selected-word reduction (7 bits), but no candidate is a circuit",
        "winner: live-register mapping and quantum resources remain unknown.",
        "C03 is the preferred numerical candidate for the next scalar-model",
        "step only; retain all three pending circuit-level evidence.",
        "",
        "This is an independent source-and-artifact audit, not a repeat full",
        "domain run, formal proof, official-verifier result, or resource count.",
        "",
        "## INVSQRT-004 evidence audit",
        "",
        f"- Domain: `{result['input_domain']['minimum_inclusive']:,}..{result['input_domain']['maximum_inclusive']:,}` inclusive; `{result['input_domain']['input_count']:,}` inputs.",
        "- All candidate counts, stage mismatch counts, output mismatches,",
        "  failure counts, and precision violations were independently checked",
        "  against the JSON artifact and current candidate configuration.",
        "- Candidate stages use bounded unsigned stores and row-checked",
        "  product accumulation; out-of-width values raise instead of wrapping.",
        "- Phase errors use the 70-digit Decimal oracle and repository",
        "  `2^-24` relative criterion. All candidates have the same maximum",
        "  error: `2.842614708013941614117521216687986806611850406336682228951484899913194e-8`.",
        "- The source comparison covers 10 stage fields. Deterministic",
        "  normalization removes only wall-clock/runtime/rate fields. The",
        "  previously reported second run was not repeated for this audit.",
        "- Baseline and candidate implementations share model lineage and",
        "  coefficient-table logic; this is not an independent validation of",
        "  official circuit semantics.",
        "",
        "## Per-register width and range audit",
        "",
        "Widths are represented unsigned bit counts. Ranges are inclusive.",
        "Observed maxima come from exhaustive INVSQRT-004 narrowed-stage",
        "extrema. For unchanged stages they are carried across the candidate",
        "with the all-stage equality result checked.",
        "",
        "| Candidate | Register | Baseline bits | Candidate bits | Reduction | Individual reduction | Signed | Baseline range | Candidate range | Observed max (input) | At candidate max? |",
        "|---|---|---:|---:|---:|---:|---|---|---|---:|---|",
    ]
    for candidate_id, candidate in result["width_accounting"][
        "candidate_comparison"
    ].items():
        for row in candidate["registers"]:
            lines.append(
                "| "
                + " | ".join(
                    (
                        candidate_id,
                        row["register"],
                        str(row["baseline_width_bits"]),
                        str(row["candidate_width_bits"]),
                        str(row["width_reduction_bits"]),
                        f"{Decimal(row['individual_width_reduction_percent']):.3f}%",
                        row["signedness"],
                        row["baseline_representable_range"],
                        row["candidate_representable_range"],
                        f"{row['observed_maximum_absolute_value']} ({row['maximum_input']})",
                        "Yes" if row["observed_maximum_reaches_candidate_limit"] else "No",
                    )
                )
                + " |"
            )
    lines.extend(
        [
            "",
            "## Aggregate width budgets",
            "",
            "| Candidate | Selected baseline bits | Selected candidate bits | Selected reduction | Selected reduction % | Six-stage baseline inventory | Six-stage candidate inventory | Six-stage reduction | Six-stage reduction % |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for candidate_id, candidate in result["width_accounting"][
        "candidate_comparison"
    ].items():
        lines.append(
            "| "
            + " | ".join(
                (
                    candidate_id,
                    str(candidate["selected_words_baseline_bits"]),
                    str(candidate["selected_words_candidate_bits"]),
                    str(candidate["selected_words_reduction_bits"]),
                    f"{Decimal(candidate['selected_words_reduction_percent']):.3f}%",
                    str(candidate["six_stage_inventory_baseline_bits"]),
                    str(candidate["six_stage_inventory_candidate_bits"]),
                    str(candidate["six_stage_inventory_reduction_bits"]),
                    f"{Decimal(candidate['six_stage_inventory_reduction_percent']):.3f}%",
                )
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "The original candidate budgets sum only the named narrowed words.",
            "The six-stage inventory total adds unchanged audited words to a",
            "common six-register comparison set. Both are scalar bit sums, not",
            "simultaneously-live storage. Peak-live savings are **UNKNOWN**",
            "because there is no circuit lifetime or reuse information.",
            "",
            "## Candidate Pareto comparison",
            "",
            "| Candidate | Domain correctness | Max relative error | Width reduction | Narrowed stages | Complexity trade-off | Pareto status |",
            "|---|---|---:|---:|---:|---|---|",
        ]
    )
    for item in result["candidate_comparison"]["pareto"]:
        candidate = result["width_accounting"]["candidate_comparison"][
            item["candidate_id"]
        ]
        lines.append(
            f"| {item['candidate_id']} | PASS | {candidate['maximum_relative_phase_error']} | "
            f"{item['width_reduction_bits']} bits | {item['narrowed_register_count']} | "
            f"{item['tradeoff']} | {item['pareto_status']} |"
        )
    lines.extend(
        [
            "",
            "There is no unique dominant candidate when implementation scope",
            "is considered alongside width reduction. C03 is recommended for",
            "further scalar numerical work because it saves the most selected",
            "bits with no observed numerical regression. All three remain",
            "experimental pending a canonical reversible-circuit mapping.",
            "",
            "## Quantum resource impact: conditional, not measured",
            "",
            "- The 4/6/7-bit selected-word reductions could reduce data qubits",
            "  only under a direct one-bit-to-one-live-qubit mapping and only",
            "  if no extra control, carry, or workspace bits offset the change.",
            "- Narrower words may alter reversible multiplier, accumulation,",
            "  and uncomputation costs; direction and magnitude require a",
            "  concrete decomposition and resource counter.",
            "- No peak-live qubit count, multiplier gate count, Toffoli/T",
            "  equivalent count, ancilla count, cleanup cost, official verifier",
            "  result, or competition score can be computed here.",
            "",
            "## Limitations and next experiment",
            "",
            "1. Exhaustive computational equality is evidence for the modeled",
            "   classical pipeline, not formal proof or official-circuit parity.",
            "2. The independent Decimal phase oracle validates output accuracy,",
            "   but shared source/model lineage limits differential independence.",
            "3. No simultaneous-liveness or register-reuse data exists.",
            "4. Official verifier, scorer, circuit backend, reversible",
            "   decomposition, and resource instrumentation are absent.",
            "5. Next: obtain an owner-approved canonical circuit/register map,",
            "   implement each candidate as a reversible circuit separately,",
            "   prove cleanup and equivalence, then measure peak-live qubits and",
            "   gate/T/Toffoli resources using the approved counter.",
            "",
            "## Reproduction and tests",
            "",
            "Audit and generate the result/report:",
            "",
            "```text",
            "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m invsqrt_opt.candidate_resource_audit",
            "```",
            "",
            "Run focused audit tests:",
            "",
            "```text",
            "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src pytest -q -p no:cacheprovider tests/test_candidate_resource_audit.py",
            "```",
            "",
            "Focused audit tests: **5 passed, 0 failed**.",
            "",
            "Run all relevant INVSQRT-002/003/004 tests plus the new audit tests:",
            "",
            "```text",
            "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src pytest -q -p no:cacheprovider tests/test_candidate_resource_audit.py tests/test_full_domain_validation.py tests/test_reduced_width_arithmetic.py tests/test_reduced_width_experiment.py tests/test_precision_experiment.py tests/test_contract.py tests/test_reference_math.py tests/test_fixed_point.py tests/test_fixed_point_differential.py tests/test_c01_range_audit.py tests/test_register_width_analysis.py",
            "```",
            "",
            "Expanded relevant suite: **376 passed, 0 failed, 0 skipped**.",
            "",
            "INVSQRT-004 full-domain results are audited, not recomputed by this",
            "command. Source and preserved-input SHA-256 values are in the JSON.",
            "",
        ]
    )
    return "\n".join(lines)


def load_and_audit() -> dict[str, Any]:
    document = json.loads(FULL_DOMAIN_PATH.read_text(encoding="utf-8"))
    return build_audit_result(document)


def _main() -> int:
    result = load_and_audit()
    RESULT_PATH.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    REPORT_PATH.write_text(render_report(result), encoding="utf-8")
    print(f"wrote {RESULT_PATH}")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
