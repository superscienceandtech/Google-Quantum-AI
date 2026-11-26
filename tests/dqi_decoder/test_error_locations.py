import unittest
from unittest.mock import patch

from dqi_decoder.error_locations import (
    DQI_ERROR_POSITION_COUNT,
    DQI_MAX_ERROR_LOCATIONS,
    DQI_PRIMITIVE_ELEMENT,
    ErrorLocationResult,
    NoErrorLocations,
    evaluate_error_locations,
)
from dqi_decoder.field import FIELD_SIZE
from dqi_decoder.iterative_eea import (
    ZeroSyndromeTerminal,
    xor_accumulate_bounded_iterative_eea,
)
from dqi_decoder.locator_polynomial import (
    LOCATOR_REGISTER_WIDTH,
    xor_accumulate_error_locator,
)
from dqi_decoder.reversible_evaluation import (
    xor_accumulate_polynomial_evaluation,
)
from dqi_decoder.syndrome import DQI_SYNDROME_COUNT

_FIELD_DEGREE = 12
_FIELD_MODULUS = 0x1053


def _reference_multiply(left: int, right: int) -> int:
    product = 0
    while right:
        if right & 1:
            product ^= left
        right >>= 1
        left <<= 1
    while product.bit_length() > _FIELD_DEGREE:
        product ^= _FIELD_MODULUS << (
            product.bit_length() - _FIELD_DEGREE - 1
        )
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
        raise ZeroDivisionError("zero has no multiplicative inverse")
    return _reference_power(value, FIELD_SIZE - 2)


def _reference_evaluate(
    polynomial: tuple[int, ...],
    point: int,
) -> int:
    value = 0
    for coefficient in reversed(polynomial):
        value = _reference_multiply(value, point) ^ coefficient
    return value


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


def _reference_locator(positions: tuple[int, ...]) -> tuple[int, ...]:
    locator = (1,)
    for position in positions:
        factor = (1, _reference_power(DQI_PRIMITIVE_ELEMENT, position))
        locator = _reference_polynomial_multiply(locator, factor)
    return locator + (0,) * (LOCATOR_REGISTER_WIDTH - len(locator))


def _reference_syndrome(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    syndrome = []
    for syndrome_index in range(DQI_SYNDROME_COUNT):
        value = 0
        for position, magnitude in errors:
            value ^= _reference_multiply(
                magnitude,
                _reference_power(
                    DQI_PRIMITIVE_ELEMENT,
                    (syndrome_index + 1) * position,
                ),
            )
        syndrome.append(value)
    return tuple(syndrome)


class ErrorLocationTests(unittest.TestCase):
    def test_constant_one_locator_has_no_roots(self):
        locator = (1,) + (0,) * (LOCATOR_REGISTER_WIDTH - 1)
        result = evaluate_error_locations(locator)
        self.assertEqual(
            result,
            ErrorLocationResult(
                locator=locator,
                positions=(),
                evaluated_points=DQI_ERROR_POSITION_COUNT,
            ),
        )

    def test_quadratic_with_no_field_roots_is_rejected(self):
        locator = (1, 0x002, 1) + (0,) * (LOCATOR_REGISTER_WIDTH - 3)
        roots = tuple(
            point
            for point in range(1, FIELD_SIZE)
            if _reference_evaluate(locator, point) == 0
        )
        self.assertEqual(roots, ())
        with self.assertRaisesRegex(NoErrorLocations, "complete set"):
            evaluate_error_locations(locator)

    def test_first_and_last_zero_based_positions_are_found(self):
        positions = (0, DQI_ERROR_POSITION_COUNT - 1)
        locator = _reference_locator(positions)
        result = evaluate_error_locations(locator)
        self.assertEqual(result.positions, positions)
        self.assertEqual(result.locator, locator)
        self.assertEqual(result.evaluated_points, 4095)

    def test_multiple_distinct_roots_match_independent_horner_oracle(self):
        positions = (2, 19, 1024, 4094)
        locator = _reference_locator(positions)
        expected = tuple(
            position
            for position in range(DQI_ERROR_POSITION_COUNT)
            if _reference_evaluate(
                locator,
                _reference_inverse(
                    _reference_power(DQI_PRIMITIVE_ELEMENT, position)
                ),
            )
            == 0
        )
        result = evaluate_error_locations(locator)
        self.assertEqual(expected, positions)
        self.assertEqual(result.positions, expected)

    def test_repeated_root_is_rejected_instead_of_returning_partial_positions(self):
        position = 17
        factor = (
            1,
            _reference_power(DQI_PRIMITIVE_ELEMENT, position),
        )
        repeated = _reference_polynomial_multiply(factor, factor)
        locator = repeated + (0,) * (LOCATOR_REGISTER_WIDTH - len(repeated))
        with self.assertRaisesRegex(NoErrorLocations, "complete set"):
            evaluate_error_locations(locator)

    def test_trailing_zero_coefficients_are_permitted_padding(self):
        locator = _reference_locator((7, 31))
        self.assertFalse(any(locator[3:]))
        padded_locator = locator[:4] + (0,) * (LOCATOR_REGISTER_WIDTH - 4)
        result = evaluate_error_locations(padded_locator)
        self.assertEqual(result.positions, (7, 31))
        self.assertEqual(result.locator, padded_locator)

    def test_root_at_zero_is_excluded_by_normalization_contract(self):
        root_at_zero = (0, 1) + (0,) * (LOCATOR_REGISTER_WIDTH - 2)
        with self.assertRaisesRegex(ValueError, "constant coefficient"):
            evaluate_error_locations(root_at_zero)

    def test_invalid_width_and_field_values_are_rejected(self):
        for locator in (
            (),
            (1,) * (LOCATOR_REGISTER_WIDTH - 1),
            (1,) * (LOCATOR_REGISTER_WIDTH + 1),
        ):
            with self.subTest(width=len(locator)), self.assertRaises(ValueError):
                evaluate_error_locations(locator)
        invalid_values = (
            (1, True) + (0,) * (LOCATOR_REGISTER_WIDTH - 2),
            (1, 0x1000) + (0,) * (LOCATOR_REGISTER_WIDTH - 2),
        )
        for locator in invalid_values:
            with self.subTest(locator=locator), self.assertRaises(
                (TypeError, ValueError)
            ):
                evaluate_error_locations(locator)

    def test_invalid_normalization_and_all_zero_locator_are_rejected(self):
        for locator in (
            (0,) * LOCATOR_REGISTER_WIDTH,
            (2, 1) + (0,) * (LOCATOR_REGISTER_WIDTH - 2),
        ):
            with self.subTest(locator=locator), self.assertRaisesRegex(
                ValueError,
                "constant coefficient",
            ):
                evaluate_error_locations(locator)

    def test_zero_syndrome_terminal_is_rejected(self):
        terminal = xor_accumulate_bounded_iterative_eea(
            (0,) * DQI_SYNDROME_COUNT
        )
        self.assertIsInstance(terminal, ZeroSyndromeTerminal)
        with self.assertRaisesRegex(ValueError, "no locator"):
            evaluate_error_locations(terminal)

    def test_locator_input_is_preserved_and_calls_are_deterministic(self):
        locator = _reference_locator((0, 12, 4094))
        original_locator = locator
        first = evaluate_error_locations(locator)
        second = evaluate_error_locations(locator)
        self.assertEqual(locator, original_locator)
        self.assertEqual(first.locator, original_locator)
        self.assertEqual(second.locator, original_locator)
        self.assertEqual(first.positions, second.positions)
        self.assertEqual(first.positions, (0, 12, 4094))

    def test_primitive_sequence_covers_every_nonzero_field_element(self):
        locator = _reference_locator((0, 1))
        observed_points: list[int] = []

        def nonroot_evaluation(
            polynomial: tuple[int, ...],
            point: int,
            target: tuple[int, ...],
        ) -> tuple[tuple[int, ...], int, tuple[int, ...]]:
            observed_points.append(point)
            return polynomial, point, (1,)

        with patch(
            "dqi_decoder.error_locations.xor_accumulate_polynomial_evaluation",
            side_effect=nonroot_evaluation,
        ):
            with self.assertRaises(NoErrorLocations):
                evaluate_error_locations(locator)

        self.assertEqual(len(observed_points), DQI_ERROR_POSITION_COUNT)
        self.assertEqual(len(set(observed_points)), DQI_ERROR_POSITION_COUNT)
        self.assertEqual(set(observed_points), set(range(1, FIELD_SIZE)))

    def test_root_count_above_capacity_fails_closed(self):
        locator = _reference_locator((3,))
        with patch(
            "dqi_decoder.error_locations.xor_accumulate_polynomial_evaluation",
            side_effect=lambda polynomial, point, target: (
                polynomial,
                point,
                (0,),
            ),
        ) as evaluation:
            with self.assertRaisesRegex(
                NoErrorLocations,
                "supported error capacity",
            ):
                evaluate_error_locations(locator)
        self.assertEqual(evaluation.call_count, DQI_MAX_ERROR_LOCATIONS + 1)

    def test_p021_locator_interface_agrees_with_independent_positions(self):
        errors = ((4094, 0x5A1), (12, 0x17C), (0, 0xABC))
        syndrome = _reference_syndrome(errors)
        eea_result = xor_accumulate_bounded_iterative_eea(syndrome)
        _, locator = xor_accumulate_error_locator(
            eea_result,
            (0,) * LOCATOR_REGISTER_WIDTH,
        )
        result = evaluate_error_locations(locator)
        self.assertEqual(result.positions, (0, 12, 4094))

    def test_uses_reversible_evaluation_primitive_and_full_scan_count(self):
        locator = _reference_locator((0,))
        with patch(
            "dqi_decoder.error_locations.xor_accumulate_polynomial_evaluation",
            wraps=xor_accumulate_polynomial_evaluation,
        ) as evaluation:
            result = evaluate_error_locations(locator)
        self.assertEqual(evaluation.call_count, DQI_ERROR_POSITION_COUNT)
        self.assertEqual(result.evaluated_points, DQI_ERROR_POSITION_COUNT)
        self.assertEqual(result.positions, (0,))


if __name__ == "__main__":
    unittest.main()
