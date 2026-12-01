"""Independent adversarial checks for the bounded P025 decoder."""

import unittest
from unittest.mock import patch

from dqi_decoder import DQI_ERROR_SYMBOL_COUNT, DQI_SYNDROME_COUNT
from dqi_decoder.error_evaluator import (
    EVALUATOR_REGISTER_WIDTH,
    xor_accumulate_error_evaluator,
)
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
from dqi_decoder.field import (
    FIELD_DEGREE,
    FIELD_MODULUS_POLYNOMIAL,
    FIELD_SIZE,
    inverse,
    multiply,
)
from dqi_decoder.full_decoder import decode_syndrome
from dqi_decoder.iterative_eea import ZeroSyndromeTerminal
from dqi_decoder.locator_polynomial import LOCATOR_REGISTER_WIDTH
from dqi_decoder.syndrome import compute_dqi_syndrome

_MODULUS = 0x1053
_ALPHA = 2
_MASK = (1 << FIELD_DEGREE) - 1


def _reference_multiply(left: int, right: int) -> int:
    product = 0
    left_bit = 0
    while right:
        if right & 1:
            product ^= left << left_bit
        right >>= 1
        left_bit += 1
    while product.bit_length() > FIELD_DEGREE:
        shift = product.bit_length() - FIELD_DEGREE - 1
        product ^= _MODULUS << shift
    return product & _MASK


def _reference_power(base: int, exponent: int) -> int:
    result = 1
    factor = base
    while exponent:
        if exponent & 1:
            result = _reference_multiply(result, factor)
        factor = _reference_multiply(factor, factor)
        exponent >>= 1
    return result


def _reference_inverse(value: int) -> int:
    if value == 0:
        raise ValueError("zero has no inverse")
    return _reference_power(value, FIELD_SIZE - 2)


def _reference_polynomial_product(
    left: tuple[int, ...],
    right: tuple[int, ...],
) -> tuple[int, ...]:
    if not left or not right:
        return ()
    result = [0] * (len(left) + len(right) - 1)
    for left_index, left_value in enumerate(left):
        for right_index, right_value in enumerate(right):
            result[left_index + right_index] ^= _reference_multiply(
                left_value,
                right_value,
            )
    return tuple(result)


def _reference_evaluate(polynomial: tuple[int, ...], point: int) -> int:
    value = 0
    for coefficient in reversed(polynomial):
        value = _reference_multiply(value, point) ^ coefficient
    return value


def _reference_derivative(polynomial: tuple[int, ...]) -> tuple[int, ...]:
    derivative = [0] * max(0, len(polynomial) - 1)
    for exponent in range(1, len(polynomial), 2):
        derivative[exponent - 1] = polynomial[exponent]
    return tuple(derivative)


def _reference_magnitudes(
    evaluator: tuple[int, ...],
    locator: tuple[int, ...],
    positions: tuple[int, ...],
) -> tuple[tuple[int, int], ...]:
    derivative = _reference_derivative(locator)
    recovered = []
    for position in positions:
        point = _reference_power(_ALPHA, (-position) % DQI_ERROR_POSITION_COUNT)
        numerator = _reference_evaluate(evaluator, point)
        denominator = _reference_evaluate(derivative, point)
        if denominator == 0:
            raise ValueError("zero reference derivative")
        magnitude = _reference_multiply(
            numerator,
            _reference_inverse(denominator),
        )
        recovered.append((position, magnitude))
    return tuple(recovered)


def _reference_syndrome(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    result = []
    for syndrome_index in range(DQI_SYNDROME_COUNT):
        value = 0
        for position, magnitude in errors:
            value ^= _reference_multiply(
                magnitude,
                _reference_power(_ALPHA, (syndrome_index + 1) * position),
            )
        result.append(value)
    return tuple(result)


def _reference_locator(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    locator = (1,)
    for position, magnitude in errors:
        if magnitude:
            locator = _reference_polynomial_product(
                locator,
                (1, _reference_power(_ALPHA, position)),
            )
    return locator + (0,) * (LOCATOR_REGISTER_WIDTH - len(locator))


def _reference_evaluator(
    syndrome: tuple[int, ...],
    locator: tuple[int, ...],
) -> tuple[int, ...]:
    product = _reference_polynomial_product(syndrome, locator)
    return tuple(
        product[index] if index < len(product) else 0
        for index in range(EVALUATOR_REGISTER_WIDTH)
    )


def _pattern(weight: int) -> tuple[tuple[int, int], ...]:
    if weight == 0:
        return ()
    if weight == 1:
        positions = [4094]
    elif weight == 2:
        positions = [0, 4094]
    elif weight == 5:
        positions = [0, 1, 2, 2047, 4094]
    else:
        positions = [0, 1, 2047, 4093, 4094]
        candidate = 17
        while len(positions) < weight:
            position = (candidate * 113 + 29) % DQI_ERROR_POSITION_COUNT
            if position not in positions:
                positions.append(position)
            candidate += 1
    return tuple(
        (
            position,
            ((position * 0x129) ^ (index * 0x31) ^ 0xA53) & _MASK or 1,
        )
        for index, position in enumerate(positions)
    )


def _error_vector(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    result = [0] * DQI_ERROR_SYMBOL_COUNT
    for position, magnitude in errors:
        result[position] = magnitude
    return tuple(result)


class P026IndependentAuditTests(unittest.TestCase):
    def test_field_oracle_checks_modulus_and_complete_alpha_cycle(self):
        self.assertEqual(FIELD_DEGREE, 12)
        self.assertEqual(FIELD_SIZE, 1 << FIELD_DEGREE)
        self.assertEqual(FIELD_MODULUS_POLYNOMIAL, _MODULUS)
        self.assertEqual(_reference_multiply(0xFFF, 0xFFF), 0xF8A)
        self.assertEqual(multiply(0xFFF, 0xFFF), 0xF8A)

        seen = set()
        value = 1
        for _ in range(DQI_ERROR_POSITION_COUNT):
            self.assertNotEqual(value, 0)
            self.assertNotIn(value, seen)
            seen.add(value)
            self.assertEqual(value, _reference_power(_ALPHA, len(seen) - 1))
            value = _reference_multiply(value, _ALPHA)
        self.assertEqual(len(seen), DQI_ERROR_POSITION_COUNT)
        self.assertEqual(value, 1)
        for prime_factor in (3, 5, 7, 13):
            self.assertNotEqual(
                _reference_power(
                    _ALPHA,
                    DQI_ERROR_POSITION_COUNT // prime_factor,
                ),
                1,
            )
        for element in (1, 2, 0x46, 0x800, 0xA52, 0xFFF):
            expected_inverse = _reference_inverse(element)
            self.assertEqual(inverse(element), expected_inverse)
            self.assertEqual(
                _reference_multiply(element, expected_inverse),
                1,
            )
        with self.assertRaises(ValueError):
            inverse(0)

    def test_zero_through_maximum_weight_against_independent_pipeline(self):
        for weight in (0, 1, 2, 5, 34, 35):
            errors = _pattern(weight)
            syndrome = _reference_syndrome(errors)
            with self.subTest(weight=weight):
                self.assertEqual(len(syndrome), DQI_SYNDROME_COUNT)
                self.assertEqual(
                    compute_dqi_syndrome(_error_vector(errors)),
                    syndrome,
                )
                result = decode_syndrome(syndrome)

                if weight == 0:
                    self.assertEqual(result.status, "no_error")
                    self.assertIsNone(result.error_symbols)
                    self.assertIsNone(result.locator_polynomial)
                    self.assertIsNone(result.evaluator_polynomial)
                    continue

                expected_locator = _reference_locator(errors)
                expected_evaluator = _reference_evaluator(
                    syndrome,
                    expected_locator,
                )
                self.assertEqual(result.status, "decoded")
                self.assertEqual(result.error_symbols, _error_vector(errors))
                self.assertEqual(
                    result.error_positions,
                    tuple(sorted(position for position, _ in errors)),
                )
                self.assertEqual(
                    result.position_magnitudes,
                    tuple(sorted(errors)),
                )
                self.assertEqual(
                    result.position_magnitudes,
                    _reference_magnitudes(
                        expected_evaluator,
                        expected_locator,
                        tuple(sorted(position for position, _ in errors)),
                    ),
                )
                self.assertEqual(result.locator_polynomial, expected_locator)
                self.assertEqual(
                    result.evaluator_polynomial,
                    expected_evaluator,
                )
                self.assertEqual(
                    _reference_syndrome(result.position_magnitudes),
                    syndrome,
                )

    def test_evaluator_discards_degree_70_but_retains_degree_69(self):
        syndrome = (0,) * 69 + (1,)
        locator = (1, 1) + (0,) * (LOCATOR_REGISTER_WIDTH - 2)
        target = (0x123,) * EVALUATOR_REGISTER_WIDTH
        source_snapshots = (syndrome, locator, target)

        returned_syndrome, returned_locator, result = (
            xor_accumulate_error_evaluator(syndrome, locator, target)
        )

        expected_product = _reference_polynomial_product(syndrome, locator)
        expected = tuple(
            target[index]
            ^ (expected_product[index] if index < len(expected_product) else 0)
            for index in range(EVALUATOR_REGISTER_WIDTH)
        )
        self.assertEqual(expected_product[69], 1)
        self.assertEqual(expected_product[70], 1)
        self.assertEqual(result, expected)
        self.assertEqual(returned_syndrome, syndrome)
        self.assertEqual(returned_locator, locator)
        self.assertEqual((syndrome, locator, target), source_snapshots)

    def test_zero_magnitude_is_not_an_error_location(self):
        errors = ((7, 0),)
        syndrome = _reference_syndrome(errors)
        self.assertEqual(syndrome, (0,) * DQI_SYNDROME_COUNT)
        result = decode_syndrome(syndrome)
        self.assertEqual(result.status, "no_error")

    def test_root_search_rejects_repeated_and_malformed_locators(self):
        repeated_root = _reference_polynomial_product((1, 1), (1, 1))
        locator = repeated_root + (0,) * (
            LOCATOR_REGISTER_WIDTH - len(repeated_root)
        )
        with self.assertRaises(NoErrorLocations):
            evaluate_error_locations(locator)
        with self.assertRaises(ValueError):
            evaluate_error_locations((2,) + (0,) * (LOCATOR_REGISTER_WIDTH - 1))
        with self.assertRaises(ValueError):
            evaluate_error_locations((1,) * (LOCATOR_REGISTER_WIDTH - 1))

        constant_one = (1,) + (0,) * (LOCATOR_REGISTER_WIDTH - 1)
        result = evaluate_error_locations(constant_one)
        self.assertEqual(result.positions, ())
        self.assertEqual(result.evaluated_points, DQI_ERROR_POSITION_COUNT)

    def test_root_search_uses_all_inverse_points_and_zero_based_positions(self):
        errors = ((0, 0x123), (1, 0x456), (4094, 0xABC))
        locator = _reference_locator(errors)
        locations = evaluate_error_locations(locator)

        self.assertEqual(locations.positions, (0, 1, 4094))
        self.assertEqual(locations.evaluated_points, 4095)
        for position in locations.positions:
            inverse_location = _reference_power(
                _ALPHA,
                (-position) % DQI_ERROR_POSITION_COUNT,
            )
            self.assertEqual(
                _reference_evaluate(locator, inverse_location),
                0,
            )
        position_one_locator = _reference_locator(((1, 0x321),))
        self.assertEqual(
            _reference_evaluate(
                position_one_locator,
                _reference_power(_ALPHA, -1 % DQI_ERROR_POSITION_COUNT),
            ),
            0,
        )
        self.assertNotEqual(
            _reference_evaluate(position_one_locator, _reference_power(_ALPHA, 1)),
            0,
        )

    def test_magnitude_api_rejects_terminal_and_corrupt_evaluator(self):
        terminal = ZeroSyndromeTerminal((0,) * DQI_SYNDROME_COUNT)
        locator = (1,) + (0,) * (LOCATOR_REGISTER_WIDTH - 1)
        evaluator = (0,) * EVALUATOR_REGISTER_WIDTH
        locations = ErrorLocationResult(locator, (), DQI_ERROR_POSITION_COUNT)
        with self.assertRaises(ValueError):
            recover_error_magnitudes(terminal, locator, evaluator, locations)

        errors = ((9, 0x456),)
        syndrome = _reference_syndrome(errors)
        valid_locator = _reference_locator(errors)
        valid_evaluator = _reference_evaluator(syndrome, valid_locator)
        valid_locations = evaluate_error_locations(valid_locator)
        corrupted = (valid_evaluator[0] ^ 1,) + valid_evaluator[1:]
        with self.assertRaises(ValueError):
            recover_error_magnitudes(
                syndrome,
                valid_locator,
                corrupted,
                valid_locations,
            )

    def test_zero_derivative_denominator_is_rejected(self):
        errors = ((13, 0x37A),)
        syndrome = _reference_syndrome(errors)
        locator = _reference_locator(errors)
        evaluator = _reference_evaluator(syndrome, locator)
        locations = evaluate_error_locations(locator)
        with patch(
            "dqi_decoder.error_magnitudes._evaluate",
            side_effect=(0, 0),
        ):
            with self.assertRaises(NoErrorMagnitudes):
                recover_error_magnitudes(
                    syndrome,
                    locator,
                    evaluator,
                    locations,
                )

    def test_mutable_and_immutable_inputs_are_equivalent_and_preserved(self):
        errors = _pattern(5)
        syndrome_list = list(_reference_syndrome(errors))
        before = syndrome_list.copy()
        first = decode_syndrome(syndrome_list)
        second = decode_syndrome(tuple(syndrome_list))
        self.assertEqual(syndrome_list, before)
        self.assertEqual(first.status, "decoded")
        self.assertEqual(second.status, "decoded")
        self.assertEqual(first.error_symbols, second.error_symbols)
        self.assertEqual(first.locator_polynomial, second.locator_polynomial)
        self.assertEqual(first.position_magnitudes, second.position_magnitudes)

    def test_invalid_coefficient_is_not_accepted(self):
        invalid = (0,) * (DQI_SYNDROME_COUNT - 1) + (FIELD_SIZE,)
        result = decode_syndrome(invalid)
        self.assertEqual(result.status, "invalid_input")
        self.assertIsNone(result.error_symbols)
        self.assertIsNone(result.position_magnitudes)

    def test_failures_have_no_partial_payload_and_unexpected_faults_propagate(self):
        malformed = decode_syndrome((0,) * (DQI_SYNDROME_COUNT - 1))
        self.assertEqual(malformed.status, "invalid_input")
        self.assertIsNone(malformed.error_symbols)
        self.assertIsNone(malformed.locator_polynomial)
        self.assertIsNone(malformed.evaluator_polynomial)

        syndrome = _reference_syndrome(((3, 0x321),))
        for stage in (
            "xor_accumulate_bounded_iterative_eea",
            "xor_accumulate_error_locator",
            "xor_accumulate_error_evaluator",
            "evaluate_error_locations",
            "recover_error_magnitudes",
            "compute_dqi_syndrome",
        ):
            with self.subTest(stage=stage):
                with patch(
                    f"dqi_decoder.full_decoder.{stage}",
                    side_effect=RuntimeError(f"injected {stage} fault"),
                ):
                    with self.assertRaisesRegex(RuntimeError, "injected"):
                        decode_syndrome(syndrome)

    def test_unrecoverable_36_error_sample_is_not_reported_as_success(self):
        errors = tuple(
            (position, ((position * 0x127) ^ 0x35) & _MASK or 1)
            for position in range(36)
        )
        syndrome = _reference_syndrome(errors)
        result = decode_syndrome(syndrome)
        if result.status == "decoded":
            self.assertLessEqual(len(result.error_positions), 35)
            self.assertEqual(
                _reference_syndrome(result.position_magnitudes),
                syndrome,
            )
            self.assertEqual(
                result.error_symbols,
                _error_vector(result.position_magnitudes),
            )
        else:
            self.assertIn(
                result.status,
                ("decoding_failure", "verification_failure"),
            )
            self.assertIsNone(result.error_symbols)
            self.assertIsNone(result.position_magnitudes)


if __name__ == "__main__":
    unittest.main()
