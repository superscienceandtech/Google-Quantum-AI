from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from invsqrt_opt.candidate_width_search import (
    _minimum_unsigned_width,
    _parse_p017_table,
    analyze_search,
    build_result,
    render_report,
    validate_result,
)


ROOT = Path(__file__).resolve().parents[1]
P017_PATH = ROOT / "docs/research/INVSQRT_P017_REGISTER_WIDTH_ANALYSIS_REPORT.md"
P004_PATH = ROOT / "results/INVSQRT_004_FULL_DOMAIN_VALIDATION_RESULTS.json"
P005_PATH = ROOT / "results/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_RESULTS.json"


@pytest.fixture(scope="module")
def evidence() -> tuple[dict, dict, dict, dict]:
    p017 = _parse_p017_table(P017_PATH.read_text(encoding="utf-8"))
    extrema = {
        "minimum_input": 1,
        "maximum_input": 3_133_452,
        "evaluated_inputs": 3_133_452,
        "entries": {
            name: {
                "minimum": row["minimum"],
                "minimum_at": row["minimum_at"],
                "maximum": row["maximum"],
                "maximum_at": row["maximum_at"],
            }
            for name, row in p017.items()
        },
    }
    p004 = json.loads(P004_PATH.read_text(encoding="utf-8"))
    p005 = json.loads(P005_PATH.read_text(encoding="utf-8"))
    return extrema, p017, p004, p005


def test_minimum_unsigned_width_boundary() -> None:
    assert _minimum_unsigned_width(0) == 1
    assert _minimum_unsigned_width(1) == 1
    assert _minimum_unsigned_width(3) == 2
    assert _minimum_unsigned_width(268_513_234) == 29
    with pytest.raises(ValueError):
        _minimum_unsigned_width(-1)


def test_p017_ranges_show_existing_c03_covers_all_further_width_opportunities(
    evidence: tuple[dict, dict, dict, dict],
) -> None:
    extrema, p017, _, _ = evidence
    result = analyze_search(extrema, p017)
    assert result["c04_found"] is False
    assert result["additional_opportunities"] == []

    rows = {row["register"]: row for row in result["stage_inventory"]}
    assert rows["coefficient_c1"]["c03_effective_width_bits"] == 16
    assert rows["coefficient_c1"]["minimum_unsigned_width_for_observed_range_bits"] == 16
    assert rows["mantissa_product"]["c03_effective_width_bits"] == 29
    assert rows["mantissa_product"]["minimum_unsigned_width_for_observed_range_bits"] == 29
    assert rows["square"]["declared_baseline_width_bits"] == 28
    assert rows["square"]["minimum_unsigned_width_for_observed_range_bits"] == 28
    assert rows["newton_correction"]["declared_baseline_width_bits"] is None
    assert rows["newton_correction"]["minimum_unsigned_width_for_observed_range_bits"] == 30
    assert rows["mantissa_product"]["unused_capacity_at_c03_width"] == 268_357_677
    assert rows["mantissa_product"]["additional_width_reduction_bits_vs_c03"] == 0


def test_range_evidence_must_match_p017(
    evidence: tuple[dict, dict, dict, dict],
) -> None:
    extrema, p017, _, _ = evidence
    changed = copy.deepcopy(extrema)
    changed["entries"]["square"]["maximum"] -= 1
    with pytest.raises(ValueError, match="differs from P017"):
        analyze_search(changed, p017)

    partial = copy.deepcopy(extrema)
    partial["evaluated_inputs"] -= 1
    with pytest.raises(ValueError, match="not full-domain"):
        analyze_search(partial, p017)


def test_no_go_result_and_candidate_evidence_are_validated(
    evidence: tuple[dict, dict, dict, dict],
) -> None:
    extrema, p017, p004, p005 = evidence
    result = build_result(
        extrema,
        p004,
        p005,
        p017,
        {"fixed_point.py": "fixture"},
        {"P017 range report": "fixture"},
    )
    validate_result(result)
    assert result["c04_status"] == "NOT_FOUND"
    assert result["candidate_comparison"]["C04"]["additional_reduction_vs_C03_bits"] == 0
    assert (
        result["candidate_comparison"]["C03_COEFFICIENTS_HORNER_PRODUCT"][
            "selected_words_reduction_percent"
        ]
        == "6.086956521739130434782608696"
    )
    assert len(
        result["candidate_comparison"]["C03_COEFFICIENTS_HORNER_PRODUCT"][
            "candidate_configuration"
        ]["narrowed_registers"]
    ) == 6

    invalid = copy.deepcopy(result)
    invalid["candidate_comparison"]["C03_COEFFICIENTS_HORNER_PRODUCT"][
        "evaluated_inputs"
    ] -= 1
    with pytest.raises(ValueError, match="coverage incomplete"):
        validate_result(invalid)


def test_report_generation_is_stable_and_does_not_claim_quantum_savings(
    evidence: tuple[dict, dict, dict, dict],
) -> None:
    extrema, p017, p004, p005 = evidence
    result = build_result(
        extrema,
        p004,
        p005,
        p017,
        {"fixed_point.py": "fixture"},
        {"P017 range report": "fixture"},
    )
    assert render_report(result) == render_report(copy.deepcopy(result))
    report = render_report(result)
    assert "C04 was not found" in report
    assert "peak-live qubits" in report
    assert "NOT FOUND" in report
