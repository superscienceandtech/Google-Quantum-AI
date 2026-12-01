import unittest
from unittest.mock import patch

from dqi_decoder import error_magnitudes
from dqi_decoder.error_evaluator import EVALUATOR_REGISTER_WIDTH
from dqi_decoder.error_locations import (
    DQI_ERROR_POSITION_COUNT,
    ErrorLocationResult,
    NoErrorLocations,
    evaluate_error_locations,
)
from dqi_decoder.error_magnitudes import (
    NoErrorMagnitudes,
    recover_error_magnitudes,
)
from dqi_decoder.field import FIELD_SIZE
from dqi_decoder.iterative_eea import xor_accumulate_bounded_iterative_eea
from dqi_decoder.locator_polynomial import LOCATOR_REGISTER_WIDTH
from dqi_decoder.syndrome import DQI_SYNDROME_COUNT

_FIELD_MODULUS = 0x1053
_PRIMITIVE_ELEMENT = 0b10


def _reference_multiply(left: int, right: int) -> int:
    product = 0
    while right:
        if right & 1:
            product ^= left
        right >>= 1
        left <<= 1
    while product.bit_length() > 12:
        product ^= _FIELD_MODULUS << (product.bit_length() - 13)
    return product


def _reference_power(base: int, exponent: int) -> int:
    result = 1
    while exponent:
        if exponent & 1:
            result = _reference_multiply(result, base)
        base = _reference_multiply(base, base)
        exponent >>= 1
    return result


def _reference_inverse(value: int) -> int:
    if value == 0:
        raise ZeroDivisionError("zero has no inverse")
    return _reference_power(value, FIELD_SIZE - 2)


def _reference_polynomial_multiply(
    left: tuple[int, ...],
    right: tuple[int, ...],
) -> tuple[int, ...]:
    product = [0] * (len(left) + len(right) - 1)
    for left_index, left_value in enumerate(left):
        for right_index, right_value in enumerate(right):
            product[left_index + right_index] ^= _reference_multiply(
                left_value,
                right_value,
            )
    return tuple(product)


def _reference_evaluate(polynomial: tuple[int, ...], point: int) -> int:
    value = 0
    for coefficient in reversed(polynomial):
        value = _reference_multiply(value, point) ^ coefficient
    return value


def _reference_derivative(polynomial: tuple[int, ...]) -> tuple[int, ...]:
    derivative = [0] * max(0, len(polynomial) - 1)
    for exponent in range(1, len(polynomial), 2):
        derivative[exponent - 1] = polynomial[exponent]
    while derivative and derivative[-1] == 0:
        derivative.pop()
    return tuple(derivative)


def _reference_locator(positions: tuple[int, ...]) -> tuple[int, ...]:
    locator = (1,)
    for position in positions:
        locator = _reference_polynomial_multiply(
            locator,
            (1, _reference_power(_PRIMITIVE_ELEMENT, position)),
        )
    return locator + (0,) * (LOCATOR_REGISTER_WIDTH - len(locator))


def _reference_syndrome(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    syndromes = []
    for syndrome_index in range(DQI_SYNDROME_COUNT):
        value = 0
        for position, magnitude in errors:
            value ^= _reference_multiply(
                magnitude,
                _reference_power(
                    _PRIMITIVE_ELEMENT,
                    (syndrome_index + 1) * position,
                ),
            )
        syndromes.append(value)
    return tuple(syndromes)


def _reference_evaluator(
    syndrome: tuple[int, ...],
    locator: tuple[int, ...],
) -> tuple[int, ...]:
    product = _reference_polynomial_multiply(syndrome, locator)
    return tuple(
        product[index] if index < len(product) else 0
        for index in range(EVALUATOR_REGISTER_WIDTH)
    )


def _reference_magnitudes(
    evaluator: tuple[int, ...],
    locator: tuple[int, ...],
    positions: tuple[int, ...],
) -> tuple[tuple[int, int], ...]:
    derivative = _reference_derivative(locator)
    results = []
    for position in positions:
        point = _reference_inverse(
            _reference_power(_PRIMITIVE_ELEMENT, position)
        )
        denominator = _reference_evaluate(derivative, point)
        results.append(
            (
                position,
                _reference_multiply(
                    _reference_evaluate(evaluator, point),
                    _reference_inverse(denominator),
                ),
            )
        )
    return tuple(results)


def _prepare(
    errors: tuple[tuple[int, int], ...],
    locator_positions: tuple[int, ...] | None = None,
):
    syndrome = _reference_syndrome(errors)
    positions = (
        tuple(position for position, _ in errors)
        if locator_positions is None
        else locator_positions
    )
    locator = _reference_locator(positions)
    evaluator = _reference_evaluator(syndrome, locator)
    locations = evaluate_error_locations(locator)
    return syndrome, locator, evaluator, locations


class ErrorMagnitudeTests(unittest.TestCase):
    def test_single_errors_recover_first_interior_and_last_positions(self):
        for position, magnitude in ((0, 1), (137, 0xABC), (4094, 0xFFF)):
            with self.subTest(position=position, magnitude=magnitude):
                inputs = _prepare(((position, magnitude),))
                result = recover_error_magnitudes(*inputs)
                expected = _reference_magnitudes(
                    inputs[2],
                    inputs[1],
                    (position,),
                )
                self.assertEqual(result.position_magnitudes, expected)

    def test_multiple_errors_match_oracle_and_reconstruct_syndrome(self):
        errors = ((0, 0x053), (11, 0xA17), (2047, 0xABC), (4094, 0xFFF))
        inputs = _prepare(errors)
        result = recover_error_magnitudes(*inputs)
        expected = _reference_magnitudes(inputs[2], inputs[1], (0, 11, 2047, 4094))
        self.assertEqual(result.position_magnitudes, expected)
        self.assertEqual(
            tuple((position, magnitude) for position, magnitude in errors),
            result.position_magnitudes,
        )
        self.assertEqual(
            _reference_syndrome(result.position_magnitudes),
            inputs[0],
        )

    def test_maximum_supported_error_capacity(self):
        errors = tuple(
            (position, ((position * 0x127) ^ 0x35) & 0xFFF or 1)
            for position in range(35)
        )
        inputs = _prepare(errors)
        result = recover_error_magnitudes(*inputs)
        self.assertEqual(len(result.position_magnitudes), 35)
        self.assertEqual(result.position_magnitudes, errors)
        self.assertEqual(_reference_syndrome(result.position_magnitudes), inputs[0])

    def test_zero_numerator_at_reported_root_is_rejected(self):
        inputs = _prepare(((0, 0x123),), locator_positions=(0, 1))
        with self.assertRaisesRegex(NoErrorMagnitudes, "zero error magnitude"):
            recover_error_magnitudes(*inputs)

    def test_zero_denominator_is_rejected(self):
        inputs = _prepare(((4, 0x321),))
        original_evaluate = error_magnitudes._evaluate
        derivative = _reference_derivative(inputs[1])

        def evaluate_with_zero_denominator(polynomial, point):
            if polynomial == derivative:
                return 0
            return original_evaluate(polynomial, point)

        with patch(
            "dqi_decoder.error_magnitudes._evaluate",
            side_effect=evaluate_with_zero_denominator,
        ):
            with self.assertRaisesRegex(NoErrorMagnitudes, "repeated root"):
                recover_error_magnitudes(*inputs)

    def test_repeated_locator_root_cannot_be_forged_as_p023_success(self):
        locator = _reference_locator((7, 7))
        locations = ErrorLocationResult(
            locator=locator,
            positions=(7,),
            evaluated_points=DQI_ERROR_POSITION_COUNT,
        )
        syndrome = _reference_syndrome(((7, 0x321),))
        evaluator = _reference_evaluator(syndrome, locator)
        with self.assertRaisesRegex(ValueError, "complete locator root set"):
            recover_error_magnitudes(syndrome, locator, evaluator, locations)
        with self.assertRaises(NoErrorLocations):
            evaluate_error_locations(locator)

    def test_invalid_locator_normalization_and_register_width(self):
        inputs = _prepare(((3, 0x456),))
        syndrome, locator, evaluator, locations = inputs
        with self.assertRaisesRegex(ValueError, "exactly 36"):
            recover_error_magnitudes(
                syndrome,
                locator[:-1],
                evaluator,
                locations,
            )
        unnormalized = (2,) + locator[1:]
        invalid_locations = ErrorLocationResult(
            unnormalized,
            locations.positions,
            locations.evaluated_points,
        )
        with self.assertRaisesRegex(ValueError, "constant coefficient"):
            recover_error_magnitudes(
                syndrome,
                unnormalized,
                evaluator,
                invalid_locations,
            )

    def test_invalid_evaluator_width_and_coefficients_are_rejected(self):
        inputs = _prepare(((9, 0x789),))
        syndrome, locator, evaluator, locations = inputs
        for invalid_evaluator in (evaluator[:-1], evaluator + (0,)):
            with self.subTest(width=len(invalid_evaluator)):
                with self.assertRaisesRegex(ValueError, "exactly 70"):
                    recover_error_magnitudes(
                        syndrome,
                        locator,
                        invalid_evaluator,
                        locations,
                    )
        malformed = list(evaluator)
        malformed[0] = 4096
        with self.assertRaisesRegex(ValueError, r"\[0, 4095\]"):
            recover_error_magnitudes(
                syndrome,
                locator,
                tuple(malformed),
                locations,
            )

    def test_position_outside_domain_or_incomplete_scan_is_rejected(self):
        inputs = _prepare(((12, 0x654),))
        syndrome, locator, evaluator, locations = inputs
        malformed_results = (
            ErrorLocationResult(locator, (4095,), DQI_ERROR_POSITION_COUNT),
            ErrorLocationResult(locator, (13,), DQI_ERROR_POSITION_COUNT),
            ErrorLocationResult(locator, locations.positions, 1),
        )
        for malformed in malformed_results:
            with self.subTest(positions=malformed.positions):
                with self.assertRaises(ValueError):
                    recover_error_magnitudes(
                        syndrome,
                        locator,
                        evaluator,
                        malformed,
                    )

    def test_more_than_35_reported_positions_are_rejected(self):
        locator = _reference_locator(tuple(range(35)))
        syndrome = _reference_syndrome(((0, 0x321),))
        evaluator = _reference_evaluator(syndrome, locator)
        locations = ErrorLocationResult(
            locator,
            tuple(range(36)),
            DQI_ERROR_POSITION_COUNT,
        )
        with self.assertRaisesRegex(ValueError, "complete locator root set"):
            recover_error_magnitudes(syndrome, locator, evaluator, locations)

    def test_evaluator_must_match_p022_product(self):
        inputs = _prepare(((21, 0xA53),))
        syndrome, locator, evaluator, locations = inputs
        malformed = (evaluator[0] ^ 1,) + evaluator[1:]
        with self.assertRaisesRegex(ValueError, "does not match"):
            recover_error_magnitudes(
                syndrome,
                locator,
                malformed,
                locations,
            )

    def test_evaluator_degree_must_be_less_than_locator_degree(self):
        syndrome = (0,) * (DQI_SYNDROME_COUNT - 1) + (1,)
        locator = _reference_locator((0,))
        evaluator = _reference_evaluator(syndrome, locator)
        locations = evaluate_error_locations(locator)
        with self.assertRaisesRegex(ValueError, "degree must be less"):
            recover_error_magnitudes(syndrome, locator, evaluator, locations)

    def test_nonzero_syndrome_with_no_roots_is_not_misclassified_as_no_error(self):
        syndrome = _reference_syndrome(((1, 0xABC),))
        locator = _reference_locator(())
        evaluator = _reference_evaluator(syndrome, locator)
        locations = evaluate_error_locations(locator)
        with self.assertRaisesRegex(NoErrorMagnitudes, "P020"):
            recover_error_magnitudes(syndrome, locator, evaluator, locations)

    def test_zero_syndrome_terminal_and_zero_tuple_are_rejected(self):
        terminal = xor_accumulate_bounded_iterative_eea((0,) * DQI_SYNDROME_COUNT)
        locator = _reference_locator(())
        evaluator = (0,) * EVALUATOR_REGISTER_WIDTH
        locations = evaluate_error_locations(locator)
        with self.assertRaisesRegex(ValueError, "no-error terminal has no error magnitudes"):
            recover_error_magnitudes(terminal, locator, evaluator, locations)
        with self.assertRaisesRegex(ValueError, "zero syndrome"):
            recover_error_magnitudes(
                (0,) * DQI_SYNDROME_COUNT,
                locator,
                evaluator,
                locations,
            )

    def test_inputs_are_preserved_and_repeated_calls_are_deterministic(self):
        inputs = _prepare(((0, 0x111), (4094, 0xFFE)))
        snapshots = tuple(inputs)
        first = recover_error_magnitudes(*inputs)
        second = recover_error_magnitudes(*inputs)
        self.assertEqual(tuple(inputs), snapshots)
        self.assertEqual(first, second)
        self.assertEqual(first.syndrome, inputs[0])
        self.assertEqual(first.locator, inputs[1])
        self.assertEqual(first.evaluator, inputs[2])
        self.assertIs(first.locations, inputs[3])


if __name__ == "__main__":
    unittest.main()
