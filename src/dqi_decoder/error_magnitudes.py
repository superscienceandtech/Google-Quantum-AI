"""Bounded classical DQI error-magnitude recovery."""

from dataclasses import dataclass

from .error_evaluator import (
    EVALUATOR_REGISTER_WIDTH,
    xor_accumulate_error_evaluator,
)
from .error_locations import (
    DQI_ERROR_POSITION_COUNT,
    DQI_MAX_ERROR_LOCATIONS,
    DQI_PRIMITIVE_ELEMENT,
    ErrorLocationResult,
)
from .field import inverse, multiply, power, validate_element
from .iterative_eea import ZeroSyndromeTerminal
from .locator_polynomial import LOCATOR_REGISTER_WIDTH
from .polynomial import formal_derivative
from .reversible_evaluation import xor_accumulate_polynomial_evaluation
from .reversible_polynomial import PolynomialRegister
from .syndrome import DQI_SYNDROME_COUNT


@dataclass(frozen=True)
class ErrorMagnitudeResult:
    syndrome: PolynomialRegister
    locator: PolynomialRegister
    evaluator: PolynomialRegister
    locations: ErrorLocationResult
    position_magnitudes: tuple[tuple[int, int], ...]


class NoErrorMagnitudes(RuntimeError):
    """The supplied DQI locator/evaluator state has no supported magnitudes."""


class EvaluatorMismatchError(ValueError):
    """The evaluator does not match the P022 product for the supplied inputs."""


def _validate_register(
    register: object,
    name: str,
    width: int,
) -> PolynomialRegister:
    if type(register) is not tuple:
        raise TypeError(f"{name} must be a tuple of field elements")
    if len(register) != width:
        raise ValueError(f"{name} must contain exactly {width} coefficients")
    return tuple(validate_element(value) for value in register)


def _evaluate(polynomial: PolynomialRegister, point: int) -> int:
    _, _, target = xor_accumulate_polynomial_evaluation(
        polynomial,
        point,
        (0,),
    )
    return target[0]


def _validate_locations(
    locator: PolynomialRegister,
    locations: object,
) -> tuple[int, ...]:
    if not isinstance(locations, ErrorLocationResult):
        raise TypeError("locations must be an ErrorLocationResult from P023")
    if locations.locator != locator:
        raise ValueError("P023 locations were computed from a different locator")
    if type(locations.evaluated_points) is not int:
        raise TypeError("P023 evaluated_points must be an integer")
    if locations.evaluated_points != DQI_ERROR_POSITION_COUNT:
        raise ValueError("P023 result did not scan the complete position domain")
    if type(locations.positions) is not tuple:
        raise TypeError("P023 positions must be a tuple")

    degree = max(
        (index for index, coefficient in enumerate(locator) if coefficient),
        default=-1,
    )
    if degree > DQI_MAX_ERROR_LOCATIONS:
        raise ValueError("locator degree exceeds the supported error capacity")
    positions = locations.positions
    if len(positions) != degree or len(positions) > DQI_MAX_ERROR_LOCATIONS:
        raise ValueError("P023 positions do not form a complete locator root set")
    if any(type(position) is not int for position in positions):
        raise TypeError("error positions must be integers")
    if tuple(sorted(set(positions))) != positions:
        raise ValueError("P023 positions must be unique and ascending")
    if any(not 0 <= position < DQI_ERROR_POSITION_COUNT for position in positions):
        raise ValueError("P023 contains an unsupported error position")

    derivative = formal_derivative(locator)
    for position in positions:
        point = inverse(power(DQI_PRIMITIVE_ELEMENT, position))
        if _evaluate(locator, point) != 0:
            raise ValueError("P023 contains a position that is not a locator root")
        if _evaluate(derivative, point) == 0:
            raise NoErrorMagnitudes(
                f"locator has a repeated root at position {position}"
            )
    return positions


def recover_error_magnitudes(
    syndrome: PolynomialRegister | ZeroSyndromeTerminal,
    locator: PolynomialRegister,
    evaluator: PolynomialRegister,
    locations: ErrorLocationResult,
) -> ErrorMagnitudeResult:
    """Recover DQI error symbols from validated locator, evaluator, and roots.

    For each zero-based position ``j``, the magnitude is
    ``Omega(alpha**(-j)) / Lambda'(alpha**(-j))`` in GF(2^12). The syndrome,
    locator, evaluator, and P023 result are validated before any result is
    returned. A zero magnitude at a reported locator root is rejected because
    the DQI locator factors correspond only to nonzero error symbols.
    """
    if isinstance(syndrome, ZeroSyndromeTerminal):
        raise ValueError(
            "P020 zero-syndrome no-error terminal has no error magnitudes"
        )

    syndrome_register = _validate_register(
        syndrome,
        "syndrome",
        DQI_SYNDROME_COUNT,
    )
    if not any(syndrome_register):
        raise ValueError("zero syndrome must use the P020 no-error terminal")
    locator_register = _validate_register(
        locator,
        "locator",
        LOCATOR_REGISTER_WIDTH,
    )
    if locator_register[0] != 1:
        raise ValueError("locator constant coefficient must be one")
    evaluator_register = _validate_register(
        evaluator,
        "evaluator",
        EVALUATOR_REGISTER_WIDTH,
    )

    _, _, expected_evaluator = xor_accumulate_error_evaluator(
        syndrome_register,
        locator_register,
        (0,) * EVALUATOR_REGISTER_WIDTH,
    )
    if evaluator_register != expected_evaluator:
        raise EvaluatorMismatchError(
            "evaluator does not match the P022 syndrome-locator product"
        )

    positions = _validate_locations(locator_register, locations)
    if not positions:
        raise NoErrorMagnitudes(
            "nonzero syndrome has no error locations; use P020 for no error"
        )
    evaluator_degree = max(
        (index for index, coefficient in enumerate(evaluator_register) if coefficient),
        default=-1,
    )
    if evaluator_degree >= len(positions):
        raise ValueError(
            "evaluator degree must be less than the locator degree"
        )

    derivative = formal_derivative(locator_register)
    position_magnitudes = []
    for position in positions:
        point = inverse(power(DQI_PRIMITIVE_ELEMENT, position))
        denominator = _evaluate(derivative, point)
        if denominator == 0:
            raise NoErrorMagnitudes(
                f"locator derivative is zero at position {position}"
            )
        numerator = _evaluate(evaluator_register, point)
        magnitude = multiply(numerator, inverse(denominator))
        if magnitude == 0:
            raise NoErrorMagnitudes(
                f"zero error magnitude reported at root position {position}"
            )
        position_magnitudes.append((position, magnitude))

    return ErrorMagnitudeResult(
        syndrome=syndrome_register,
        locator=locator_register,
        evaluator=evaluator_register,
        locations=locations,
        position_magnitudes=tuple(position_magnitudes),
    )
