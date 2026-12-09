from __future__ import annotations

import pytest

from invsqrt_opt.arithmetic_dag_analysis import _stage_values
from invsqrt_opt.c07_integration_adapter import (
    C03_CANDIDATE_ID,
    C05_CANDIDATE_ID,
    C06_CANDIDATE_ID,
    C07_CANDIDATE_ID,
    evaluate,
    evaluate_c03,
    integration_contract,
    resolve_candidate,
)
from invsqrt_opt.candidate_performance_analysis import build_input_sets
from invsqrt_opt.fastpath_candidate import evaluate_c05_fastpath
from invsqrt_opt.inline_arithmetic_candidate import evaluate_c06_inline_arithmetic
from invsqrt_opt.reduced_width_arithmetic import (
    ArithmeticFailure,
    candidate_by_id,
    evaluate_reduced_width,
)
from invsqrt_opt.shared_arithmetic_config import SHARED_ARITHMETIC_CONFIG
from invsqrt_opt.shared_config_candidate import evaluate_c07_shared_config


def _c03(value: int):
    return evaluate_reduced_width(
        value,
        candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT"),
    )


def test_default_selection_is_c03() -> None:
    assert resolve_candidate().__name__ == "evaluate_c03"
    assert evaluate(2588411) == evaluate_c03(2588411)
    assert evaluate(2588411) == _c03(2588411)


def test_explicit_selections_resolve_expected_callables() -> None:
    assert resolve_candidate(C03_CANDIDATE_ID).__name__ == "evaluate_c03"
    assert resolve_candidate(C05_CANDIDATE_ID) is evaluate_c05_fastpath
    assert resolve_candidate(C06_CANDIDATE_ID) is evaluate_c06_inline_arithmetic
    assert resolve_candidate(C07_CANDIDATE_ID) is evaluate_c07_shared_config


@pytest.mark.parametrize("value", [1, 4094, 49063, 2588411, 3012415, 3133452])
def test_adapter_matches_direct_candidate_outputs(value: int) -> None:
    assert evaluate(value, C03_CANDIDATE_ID) == _c03(value)
    assert evaluate(value, C05_CANDIDATE_ID) == evaluate_c05_fastpath(value)
    assert evaluate(value, C06_CANDIDATE_ID) == evaluate_c06_inline_arithmetic(value)
    assert evaluate(value, C07_CANDIDATE_ID) == evaluate_c07_shared_config(value)


@pytest.mark.parametrize(
    "value",
    [0, 3133453, True, 1.0, "1", None],
)
def test_adapter_preserves_invalid_input_behavior(value: object) -> None:
    with pytest.raises((TypeError, ValueError, ArithmeticFailure)):
        evaluate(value)
    with pytest.raises((TypeError, ValueError, ArithmeticFailure)):
        evaluate(value, C07_CANDIDATE_ID)


def test_unknown_candidate_is_visible_and_has_no_fallback() -> None:
    with pytest.raises(ValueError, match="unknown experimental candidate"):
        resolve_candidate("NOT_A_CANDIDATE")


def test_adapter_historical_and_stratified_corpora_match_direct_calls() -> None:
    corpora = build_input_sets(seed=20261215, large_size=4096)
    for values in corpora.values():
        for value in values:
            c03 = _c03(value)
            c07 = evaluate_c07_shared_config(value)
            assert _stage_values(evaluate(value, C03_CANDIDATE_ID)) == _stage_values(c03)
            assert _stage_values(evaluate(value, C07_CANDIDATE_ID)) == _stage_values(c07)


def test_repeatability_fingerprint_and_no_hidden_switching() -> None:
    contract = integration_contract()
    assert contract["default_candidate"] == C03_CANDIDATE_ID
    assert contract["implicit_fallback"] is False
    assert contract["configuration_fingerprint"] == (
        SHARED_ARITHMETIC_CONFIG.fingerprint()
    )
    assert evaluate(2588411, C07_CANDIDATE_ID) == evaluate(
        2588411,
        C07_CANDIDATE_ID,
    )
