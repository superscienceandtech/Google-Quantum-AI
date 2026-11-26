"""Bounded input-preserving construction of a normalized DQI locator."""

from .field import inverse, validate_element
from .iterative_eea import (
    BoundedEEAResult,
    EEAInvariantError,
    EEAState,
    EEAAroundTrace,
    EEA_MAX_ROUNDS,
    EEA_THRESHOLD,
    ZeroSyndromeTerminal,
    _degree,
    _verify_bezout_state,
)
from .reversible_eea import (
    MAX_EEA_R0_WIDTH,
    MAX_EEA_R1_WIDTH,
    MAX_EEA_S_COEFFICIENT_WIDTH,
    MAX_EEA_T_COEFFICIENT_WIDTH,
)
from .reversible_polynomial import PolynomialRegister
from .reversible_primitives import (
    xor_accumulate_add,
    xor_accumulate_inverse,
    xor_accumulate_multiply,
)

LOCATOR_REGISTER_WIDTH = EEA_THRESHOLD + 1


class NoErrorLocator(ValueError):
    """The EEA result has no locator in the supported decoding domain."""


def _validate_polynomial_register(
    register: object,
    name: str,
    width: int,
) -> PolynomialRegister:
    if type(register) is not tuple:
        raise TypeError(f"{name} must be a tuple of field elements")
    if len(register) != width:
        raise ValueError(f"{name} must contain exactly {width} coefficients")
    return tuple(validate_element(value) for value in register)


def _validate_eea_result(result: object) -> BoundedEEAResult:
    if isinstance(result, ZeroSyndromeTerminal):
        raise NoErrorLocator("zero-syndrome terminal results have no locator")
    if not isinstance(result, BoundedEEAResult):
        raise TypeError("eea_result must be a BoundedEEAResult")

    syndrome = result.input_syndrome
    if type(syndrome) is not tuple or not 1 <= len(syndrome) <= MAX_EEA_R1_WIDTH:
        raise EEAInvariantError("EEA result has an invalid syndrome register")
    syndrome = tuple(validate_element(value) for value in syndrome)
    if not any(syndrome):
        raise EEAInvariantError("nonzero EEA result contains a zero syndrome")

    padded_syndrome = syndrome + (0,) * (MAX_EEA_R1_WIDTH - len(syndrome))
    dividend = (0,) * (MAX_EEA_R0_WIDTH - 1) + (1,)
    initial_state = EEAState(
        dividend,
        padded_syndrome,
        (1,) + (0,) * (MAX_EEA_S_COEFFICIENT_WIDTH - 1),
        (0,) * MAX_EEA_S_COEFFICIENT_WIDTH,
        (0,) * MAX_EEA_T_COEFFICIENT_WIDTH,
        (1,) + (0,) * (MAX_EEA_T_COEFFICIENT_WIDTH - 1),
    )
    if result.initial_state != initial_state:
        raise EEAInvariantError("EEA result has an invalid initial state")
    if result.threshold != EEA_THRESHOLD or result.round_limit != EEA_MAX_ROUNDS:
        raise EEAInvariantError("EEA result uses unsupported bounds")
    if (
        type(result.active_rounds) is not int
        or not 0 <= result.active_rounds <= EEA_MAX_ROUNDS
    ):
        raise EEAInvariantError("EEA result has an invalid active-round count")
    if type(result.trace) is not tuple or len(result.trace) != EEA_MAX_ROUNDS:
        raise EEAInvariantError("EEA result has an invalid bounded trace")

    current = initial_state
    active_rounds = 0
    for index, trace in enumerate(result.trace, start=1):
        if not isinstance(trace, EEAAroundTrace):
            raise EEAInvariantError("EEA result contains an invalid trace entry")
        if trace.round_index != index or trace.source_state != current:
            raise EEAInvariantError("EEA trace is not a continuous state path")
        should_be_active = _degree(current.r1) >= EEA_THRESHOLD
        if trace.active is not should_be_active:
            raise EEAInvariantError("EEA trace has inconsistent active control")
        if not (
            trace.source_preserved
            and trace.high_windows_zero
            and trace.temporary_outputs_cleared
        ):
            raise EEAInvariantError("EEA trace violates a cleanup invariant")
        if should_be_active:
            if (
                trace.quotient is None
                or trace.remainder is None
                or trace.s2 is None
                or trace.t2 is None
                or not trace.source_destination_registers_distinct
                or trace.next_state == current
                or trace.degree_after >= trace.degree_before
            ):
                raise EEAInvariantError("EEA trace has an invalid active round")
            active_rounds += 1
        elif (
            trace.next_state != current
            or trace.quotient is not None
            or trace.remainder is not None
            or trace.s2 is not None
            or trace.t2 is not None
        ):
            raise EEAInvariantError("EEA trace has an invalid inactive round")
        current = trace.next_state

    if active_rounds != result.active_rounds or current != result.final_state:
        raise EEAInvariantError("EEA result does not match its trace")
    if _degree(current.r1) >= EEA_THRESHOLD:
        raise EEAInvariantError("EEA result has not reached its threshold")
    expected_reason = "zero_remainder" if _degree(current.r1) < 0 else "below_threshold"
    if result.termination_reason != expected_reason:
        raise EEAInvariantError("EEA result has an inconsistent terminal reason")

    _verify_bezout_state(current, dividend, padded_syndrome)
    locator_coefficient = _validate_polynomial_register(
        current.t1,
        "locator coefficient",
        MAX_EEA_T_COEFFICIENT_WIDTH,
    )
    if _degree(locator_coefficient) > EEA_THRESHOLD:
        raise EEAInvariantError("EEA locator coefficient exceeds the radius")
    if locator_coefficient[0] == 0:
        raise NoErrorLocator("EEA locator coefficient has zero constant term")
    return result


def xor_accumulate_error_locator(
    eea_result: BoundedEEAResult | ZeroSyndromeTerminal,
    target: PolynomialRegister,
) -> tuple[BoundedEEAResult, PolynomialRegister]:
    """Accumulate the normalized EEA locator into a fixed-width target.

    The nonzero-syndrome mapping is the final ``t1`` Bézout coefficient for
    the standard initialization ``(z^70, S)``. It is scaled to constant term
    one; the input EEA result is preserved and the target must have 36 slots.
    """
    target_register = _validate_polynomial_register(
        target,
        "target",
        LOCATOR_REGISTER_WIDTH,
    )
    result = _validate_eea_result(eea_result)
    coefficient = result.final_state.t1

    inverse_scratch = 0
    _, inverse_scratch = xor_accumulate_inverse(
        coefficient[0],
        inverse_scratch,
    )
    inverse_factor = inverse_scratch

    locator_scratch = [0] * LOCATOR_REGISTER_WIDTH
    for index, value in enumerate(coefficient):
        _, _, locator_scratch[index] = xor_accumulate_multiply(
            value,
            inverse_factor,
            locator_scratch[index],
        )

    if locator_scratch[0] != 1:
        raise EEAInvariantError("normalized locator constant term is not one")

    updated_target = []
    for value, target_value in zip(locator_scratch, target_register):
        _, _, accumulated = xor_accumulate_add(
            value,
            0,
            target_value,
        )
        updated_target.append(accumulated)

    for index, value in enumerate(coefficient):
        _, _, locator_scratch[index] = xor_accumulate_multiply(
            value,
            inverse_factor,
            locator_scratch[index],
        )
    _, inverse_scratch = xor_accumulate_inverse(
        coefficient[0],
        inverse_scratch,
    )
    if any(locator_scratch) or inverse_scratch != 0:
        raise RuntimeError("locator construction scratch failed to uncompute")

    return result, tuple(updated_target)
