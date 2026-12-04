from copy import deepcopy
from decimal import Decimal

import pytest

from invsqrt_opt.contract import OFFICIAL_INVSQRT_SPEC
from invsqrt_opt.precision_experiment import WIDTH_CANDIDATES
from invsqrt_opt.reduced_width_experiment import (
    run_experiment,
    validate_result_document,
)


@pytest.fixture(scope="module")
def experiment():
    return run_experiment()


def test_experiment_uses_same_deterministic_p002_corpus(experiment):
    assert experiment["metadata"]["corpus_count"] == 387
    assert experiment["metadata"]["seed"] == 20261203
    assert experiment["metadata"]["seeded_interior_count"] == 256
    assert experiment["metadata"]["corpus_full_domain"] is False
    assert experiment["raw_results"][0]["input"] == 1
    assert experiment["raw_results"][-1]["input"] == 3_133_452
    assert any(row["input"] == 2_588_411 for row in experiment["raw_results"])


@pytest.mark.parametrize(
    "candidate_id",
    [candidate.candidate_id for candidate in WIDTH_CANDIDATES],
)
def test_candidate_arithmetic_is_independent_and_precision_checked(
    experiment, candidate_id
):
    summary = experiment["summary"]["candidates"][candidate_id]

    assert summary["evaluated_outputs"] == 387
    assert summary["arithmetic_failure_count"] == 0
    assert summary["overflow_count"] == 0
    assert summary["underflow_count"] == 0
    assert Decimal(summary["maximum_relative_phase_error"]) <= (
        Decimal(1) / (1 << OFFICIAL_INVSQRT_SPEC.precision_bits)
    )
    assert summary["candidate_pass"] is True
    assert summary["maximum_absolute_output_numerator_difference_from_baseline"] == 0
    assert summary["inputs_with_output_difference"] == 0


def test_experiment_tracks_actual_narrowed_intermediates(experiment):
    row = next(item for item in experiment["raw_results"] if item["input"] == 3_012_415)
    candidate = row["candidate_results"]["C03_COEFFICIENTS_HORNER_PRODUCT"]
    observed = {
        item["name"]: item
        for item in candidate["narrowed_register_values"]
    }
    assert set(observed) == {
        "coefficient_c1",
        "coefficient_c2",
        "coefficient_c3",
        "horner_r1",
        "horner_r2",
        "mantissa_product",
    }
    assert all(item["value"] < 1 << item["width"] for item in observed.values())


def test_all_candidate_intermediate_stages_match_baseline_on_corpus(experiment):
    for row in experiment["raw_results"]:
        for candidate in WIDTH_CANDIDATES:
            result = row["candidate_results"][candidate.candidate_id]
            assert result["failure"] is None
            assert result["stage_mismatches"] == []
            assert result["intermediates"] == row["baseline_intermediates"]


def test_candidate_and_baseline_phase_errors_use_oracle_metrics(experiment):
    baseline = experiment["summary"]["baseline"]
    candidate = experiment["summary"]["candidates"]["C03_COEFFICIENTS_HORNER_PRODUCT"]

    assert baseline["evaluated_outputs"] == 387
    assert Decimal(baseline["maximum_relative_phase_error"]) > 0
    assert candidate["maximum_relative_phase_error"] == baseline[
        "maximum_relative_phase_error"
    ]
    assert candidate["rms_absolute_phase_error_turns"] == baseline[
        "rms_absolute_phase_error_turns"
    ]
    assert experiment["precision_contract"]["official_verifier_executed"] is False


def test_result_validator_rejects_candidate_output_tampering(experiment):
    corrupted = deepcopy(experiment)
    corrupted["raw_results"][0]["candidate_results"][
        "C01_COEFFICIENT_WORDS"
    ]["output_numerator"] += 1

    with pytest.raises(ValueError):
        validate_result_document(corrupted)


def test_result_validator_rejects_precision_summary_tampering(experiment):
    corrupted = deepcopy(experiment)
    corrupted["summary"]["candidates"]["C01_COEFFICIENT_WORDS"][
        "candidate_pass"
    ] = False

    with pytest.raises(ValueError):
        validate_result_document(corrupted)


def test_repeated_experiment_is_deterministic(experiment):
    repeated = run_experiment()
    assert repeated == experiment


def test_recorded_candidate_configs_are_exactly_the_p002_candidates(experiment):
    assert experiment["candidate_configurations"] == [
        candidate.to_dict() for candidate in WIDTH_CANDIDATES
    ]
