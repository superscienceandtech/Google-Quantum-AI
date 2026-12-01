"""Bounded input-preserving construction of the DQI error evaluator."""

from .field import validate_element
from .iterative_eea import ZeroSyndromeTerminal
from .locator_polynomial import LOCATOR_REGISTER_WIDTH
from .reversible_polynomial import (
    PolynomialRegister,
    xor_accumulate_polynomial_multiply,
)
from .reversible_primitives import xor_accumulate_add
from .syndrome import DQI_SYNDROME_COUNT

EVALUATOR_TRUNCATION_EXPONENT = DQI_SYNDROME_COUNT
EVALUATOR_REGISTER_WIDTH = EVALUATOR_TRUNCATION_EXPONENT
MAX_EVALUATOR_PRODUCT_SCRATCH_WIDTH = (
    DQI_SYNDROME_COUNT + LOCATOR_REGISTER_WIDTH - 1
)
MAX_SYNDROME_REGISTER_WIDTH = DQI_SYNDROME_COUNT


def _validate_register(
    register: object,
    name: str,
    minimum_width: int,
    maximum_width: int,
) -> PolynomialRegister:
    if type(register) is not tuple:
        raise TypeError(f"{name} must be a tuple of field elements")
    if not minimum_width <= len(register) <= maximum_width:
        raise ValueError(
            f"{name} must contain between {minimum_width} and "
            f"{maximum_width} coefficients"
        )
    return tuple(validate_element(value) for value in register)


def _validate_syndrome(
    syndrome: object,
) -> PolynomialRegister:
    if isinstance(syndrome, ZeroSyndromeTerminal):
        raise ValueError(
            "zero-syndrome terminal results have no error evaluator"
        )
    register = _validate_register(
        syndrome,
        "syndrome",
        1,
        MAX_SYNDROME_REGISTER_WIDTH,
    )
    if not any(register):
        raise ValueError("zero syndrome has no evaluator in this operation")
    return register


def _validate_locator(locator: object) -> PolynomialRegister:
    register = _validate_register(
        locator,
        "locator",
        LOCATOR_REGISTER_WIDTH,
        LOCATOR_REGISTER_WIDTH,
    )
    if register[0] != 1:
        raise ValueError("locator constant coefficient must be one")
    return register


def _validate_target(target: object) -> PolynomialRegister:
    register = _validate_register(
        target,
        "target",
        EVALUATOR_REGISTER_WIDTH,
        EVALUATOR_REGISTER_WIDTH,
    )
    return register


def xor_accumulate_error_evaluator(
    syndrome: PolynomialRegister | ZeroSyndromeTerminal,
    locator: PolynomialRegister,
    target: PolynomialRegister,
) -> tuple[PolynomialRegister, PolynomialRegister, PolynomialRegister]:
    """Accumulate ``(syndrome * locator) mod z^70`` into a 70-slot target.

    The syndrome register may contain 1 through 70 low-degree-first
    coefficients, with omitted high coefficients understood as zero, and
    must be nonzero. The locator is the normalized, 36-coefficient P021
    register. The complete convolution is computed in a scratch target
    before its low 70 coefficients are XORed into ``target``.
    """
    syndrome_register = _validate_syndrome(syndrome)
    locator_register = _validate_locator(locator)
    target_register = _validate_target(target)

    product_width = len(syndrome_register) + LOCATOR_REGISTER_WIDTH - 1
    product_scratch = (0,) * product_width
    _, _, product_scratch = xor_accumulate_polynomial_multiply(
        syndrome_register,
        locator_register,
        product_scratch,
    )

    truncated_product = tuple(
        product_scratch[index] if index < product_width else 0
        for index in range(EVALUATOR_REGISTER_WIDTH)
    )
    if not any(truncated_product):
        raise RuntimeError(
            "nonzero syndrome and normalized locator produced a zero evaluator"
        )
    updated_target = []
    for product_coefficient, target_coefficient in zip(
        truncated_product,
        target_register,
    ):
        _, _, accumulated = xor_accumulate_add(
            product_coefficient,
            0,
            target_coefficient,
        )
        updated_target.append(accumulated)

    _, _, cleared_scratch = xor_accumulate_polynomial_multiply(
        syndrome_register,
        locator_register,
        product_scratch,
    )
    if any(cleared_scratch):
        raise RuntimeError("error-evaluator product scratch failed to uncompute")

    return syndrome_register, locator_register, tuple(updated_target)
