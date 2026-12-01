"""Bounded classical root search for normalized DQI error locators."""

from dataclasses import dataclass

from .field import FIELD_SIZE, inverse, multiply, validate_element
from .iterative_eea import ZeroSyndromeTerminal
from .locator_polynomial import LOCATOR_REGISTER_WIDTH
from .reversible_evaluation import xor_accumulate_polynomial_evaluation
from .reversible_polynomial import PolynomialRegister

DQI_ERROR_POSITION_COUNT = FIELD_SIZE - 1
DQI_MAX_ERROR_LOCATIONS = 35
DQI_PRIMITIVE_ELEMENT = 0b10


class NoErrorLocations(RuntimeError):
    """The normalized locator has no supported complete set of simple roots."""


@dataclass(frozen=True)
class ErrorLocationResult:
    locator: PolynomialRegister
    positions: tuple[int, ...]
    evaluated_points: int


def _validate_locator(locator: object) -> PolynomialRegister:
    if isinstance(locator, ZeroSyndromeTerminal):
        raise ValueError("zero-syndrome terminal results have no locator")
    if type(locator) is not tuple:
        raise TypeError("locator must be a tuple of field coefficients")
    if len(locator) != LOCATOR_REGISTER_WIDTH:
        raise ValueError(
            f"locator must contain exactly {LOCATOR_REGISTER_WIDTH} coefficients"
        )
    register = tuple(validate_element(coefficient) for coefficient in locator)
    if register[0] != 1:
        raise ValueError("locator constant coefficient must be one")

    degree = next(
        (
            index
            for index in range(len(register) - 1, -1, -1)
            if register[index] != 0
        ),
        -1,
    )
    if degree > DQI_MAX_ERROR_LOCATIONS:
        raise ValueError("locator degree exceeds the supported error capacity")
    return register


def evaluate_error_locations(
    locator: PolynomialRegister | ZeroSyndromeTerminal,
) -> ErrorLocationResult:
    """Search ``Lambda(alpha**(-j))`` for zero at positions ``j=0..4094``.

    The locator is the fixed-width, low-degree-first P021 register. Trailing
    zero coefficients are permitted and do not contribute to its degree. A
    nonconstant locator is accepted only when its distinct roots in the full
    DQI position domain equal its degree, excluding repeated or unsupported
    roots rather than returning a partial position list.
    """
    locator_register = _validate_locator(locator)
    locator_degree = next(
        (
            index
            for index in range(len(locator_register) - 1, -1, -1)
            if locator_register[index] != 0
        ),
        -1,
    )
    alpha_inverse = inverse(DQI_PRIMITIVE_ELEMENT)
    evaluation_point = 1
    positions: list[int] = []

    for position in range(DQI_ERROR_POSITION_COUNT):
        _, _, evaluation_target = xor_accumulate_polynomial_evaluation(
            locator_register,
            evaluation_point,
            (0,),
        )
        if evaluation_target[0] == 0:
            positions.append(position)
            if len(positions) > DQI_MAX_ERROR_LOCATIONS:
                raise NoErrorLocations(
                    "locator has more roots than the supported error capacity"
                )
        evaluation_point = multiply(evaluation_point, alpha_inverse)

    if locator_degree == 0:
        return ErrorLocationResult(
            locator=locator_register,
            positions=(),
            evaluated_points=DQI_ERROR_POSITION_COUNT,
        )
    if len(positions) != locator_degree:
        raise NoErrorLocations(
            "locator does not have a complete set of distinct roots "
            "in the DQI position domain"
        )
    return ErrorLocationResult(
        locator=locator_register,
        positions=tuple(positions),
        evaluated_points=DQI_ERROR_POSITION_COUNT,
    )
