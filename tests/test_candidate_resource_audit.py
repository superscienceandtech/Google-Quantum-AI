from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from invsqrt_opt.candidate_resource_audit import (
    build_audit_result,
    render_report,
)


ROOT = Path(__file__).resolve().parents[1]
RESULT_PATH = ROOT / "results/INVSQRT_004_FULL_DOMAIN_VALIDATION_RESULTS.json"


@pytest.fixture(scope="module")
def full_domain_result() -> dict:
    return json.loads(RESULT_PATH.read_text(encoding="utf-8"))


def test_width_totals_and_percentages_match_candidate_definitions(
    full_domain_result: dict,
) -> None:
    audit = build_audit_result(full_domain_result)
    candidates = audit["width_accounting"]["candidate_comparison"]

    assert (
        candidates["C01_COEFFICIENT_WORDS"]["selected_words_baseline_bits"],
        candidates["C01_COEFFICIENT_WORDS"]["selected_words_candidate_bits"],
        candidates["C01_COEFFICIENT_WORDS"]["selected_words_reduction_bits"],
    ) == (51, 47, 4)
    assert candidates["C01_COEFFICIENT_WORDS"][
        "selected_words_reduction_percent"
    ] == "7.843137254901960784313725490"
    assert (
        candidates["C02_COEFFICIENTS_AND_HORNER"]["selected_words_baseline_bits"],
        candidates["C02_COEFFICIENTS_AND_HORNER"]["selected_words_candidate_bits"],
        candidates["C02_COEFFICIENTS_AND_HORNER"]["selected_words_reduction_bits"],
    ) == (85, 79, 6)
    assert (
        candidates["C03_COEFFICIENTS_HORNER_PRODUCT"][
            "selected_words_baseline_bits"
        ],
        candidates["C03_COEFFICIENTS_HORNER_PRODUCT"][
            "selected_words_candidate_bits"
        ],
        candidates["C03_COEFFICIENTS_HORNER_PRODUCT"][
            "selected_words_reduction_bits"
        ],
    ) == (115, 108, 7)


def test_ranges_signedness_and_full_stage_comparison(
    full_domain_result: dict,
) -> None:
    audit = build_audit_result(full_domain_result)
    c03 = audit["width_accounting"]["candidate_comparison"][
        "C03_COEFFICIENTS_HORNER_PRODUCT"
    ]
    rows = {row["register"]: row for row in c03["registers"]}

    assert rows["coefficient_c1"]["signedness"] == "unsigned"
    assert rows["coefficient_c1"]["baseline_representable_range"] == "0..131071"
    assert rows["coefficient_c1"]["candidate_representable_range"] == "0..65535"
    assert rows["coefficient_c1"]["observed_maximum_absolute_value"] == 65025
    assert rows["coefficient_c1"]["maximum_input"] == 1
    assert rows["mantissa_product"]["baseline_width_bits"] == 30
    assert rows["mantissa_product"]["candidate_width_bits"] == 29
    assert rows["mantissa_product"]["observed_maximum_absolute_value"] == 268513234
    assert rows["mantissa_product"]["maximum_input"] == 3012415
    assert not rows["mantissa_product"]["observed_maximum_reaches_candidate_limit"]


def test_peak_live_classification_and_pareto_ranking(
    full_domain_result: dict,
) -> None:
    audit = build_audit_result(full_domain_result)

    assert audit["width_accounting"]["peak_live_register_savings"] == "UNKNOWN"
    assert [item["pareto_status"] for item in audit["candidate_comparison"]["pareto"]] == [
        "NON_DOMINATED",
        "NON_DOMINATED",
        "NON_DOMINATED",
    ]
    assert audit["candidate_comparison"]["width_reduction_ranking"] == [
        "C03_COEFFICIENTS_HORNER_PRODUCT",
        "C02_COEFFICIENTS_AND_HORNER",
        "C01_COEFFICIENT_WORDS",
    ]
    assert (
        audit["candidate_comparison"]["preferred_numerical_candidate"]
        == "C03_COEFFICIENTS_HORNER_PRODUCT"
    )


def test_incomplete_or_failed_evidence_is_rejected(
    full_domain_result: dict,
) -> None:
    incomplete = copy.deepcopy(full_domain_result)
    incomplete["candidates"]["C01_COEFFICIENT_WORDS"]["evaluated_inputs"] -= 1
    with pytest.raises(ValueError, match="Complete|complete|coverage"):
        build_audit_result(incomplete)

    failed = copy.deepcopy(full_domain_result)
    failed["candidates"]["C02_COEFFICIENTS_AND_HORNER"]["overflow_count"] = 1
    with pytest.raises(ValueError, match="overflow_count|Candidate disposition"):
        build_audit_result(failed)

    wrong_width = copy.deepcopy(full_domain_result)
    wrong_width["candidates"]["C01_COEFFICIENT_WORDS"][
        "narrowed_stage_extrema"
    ]["coefficient_c1"]["width"] = 17
    with pytest.raises(ValueError, match="Extrema width mismatch"):
        build_audit_result(wrong_width)


def test_report_generation_is_reproducible(full_domain_result: dict) -> None:
    audit = build_audit_result(full_domain_result)
    first = render_report(audit)
    second = render_report(build_audit_result(full_domain_result))
    assert first == second
    assert "UNKNOWN" in first
    assert "not a repeat full" in first
