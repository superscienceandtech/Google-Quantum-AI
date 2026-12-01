"""Expanded assurance checks for the bounded classical DQI decoder."""

import itertools
import unittest
from dataclasses import replace
from unittest.mock import patch

from dqi_decoder import DQI_ERROR_SYMBOL_COUNT, DQI_SYNDROME_COUNT
from dqi_decoder import full_decoder
from dqi_decoder.error_evaluator import EVALUATOR_REGISTER_WIDTH
from dqi_decoder.error_locations import (
    DQI_ERROR_POSITION_COUNT,
    NoErrorLocations,
)
from dqi_decoder.error_magnitudes import NoErrorMagnitudes
from dqi_decoder.full_decoder import FullDecodeResult, decode_syndrome
from dqi_decoder.iterative_eea import EEAInvariantError
from dqi_decoder.locator_polynomial import LOCATOR_REGISTER_WIDTH, NoErrorLocator

_FIELD_MODULUS = 0x1053
_FIELD_MASK = 0xFFF
_ALPHA = 2
_SMALL_MODULUS = 0b1011
_SMALL_MASK = 0b111
_SMALL_ALPHA = 2
_SMALL_LENGTH = 7
_SMALL_SYNDROME_COUNT = 4


def _multiply(left: int, right: int) -> int:
    product = 0
    bit = 0
    while right:
        if right & 1:
            product ^= left << bit
        right >>= 1
        bit += 1
    while product.bit_length() > 12:
        product ^= _FIELD_MODULUS << (product.bit_length() - 13)
    return product & _FIELD_MASK


def _power(base: int, exponent: int) -> int:
    if exponent < 0:
        base = _inverse(base)
        exponent = -exponent
    result = 1
    while exponent:
        if exponent & 1:
            result = _multiply(result, base)
        base = _multiply(base, base)
        exponent >>= 1
    return result


def _inverse(value: int) -> int:
    if value == 0:
        raise ValueError("zero has no inverse")
    return _power_nonnegative(value, 4094)


def _power_nonnegative(base: int, exponent: int) -> int:
    result = 1
    while exponent:
        if exponent & 1:
            result = _multiply(result, base)
        base = _multiply(base, base)
        exponent >>= 1
    return result


def _polynomial_product(
    left: tuple[int, ...],
    right: tuple[int, ...],
) -> tuple[int, ...]:
    if not left or not right:
        return ()
    result = [0] * (len(left) + len(right) - 1)
    for left_index, left_value in enumerate(left):
        for right_index, right_value in enumerate(right):
            result[left_index + right_index] ^= _multiply(left_value, right_value)
    return tuple(result)


def _polynomial_evaluate(polynomial: tuple[int, ...], point: int) -> int:
    value = 0
    for coefficient in reversed(polynomial):
        value = _multiply(value, point) ^ coefficient
    return value


def _derivative(polynomial: tuple[int, ...]) -> tuple[int, ...]:
    derivative = [0] * max(0, len(polynomial) - 1)
    for exponent in range(1, len(polynomial), 2):
        derivative[exponent - 1] = polynomial[exponent]
    return tuple(derivative)


def _syndrome(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    values = []
    for index in range(DQI_SYNDROME_COUNT):
        value = 0
        for position, magnitude in errors:
            value ^= _multiply(
                magnitude,
                _power(_ALPHA, (index + 1) * position),
            )
        values.append(value)
    return tuple(values)


def _locator(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    result = (1,)
    for position, magnitude in errors:
        if magnitude:
            result = _polynomial_product(
                result,
                (1, _power(_ALPHA, position)),
            )
    return result + (0,) * (LOCATOR_REGISTER_WIDTH - len(result))


def _evaluator(
    syndrome: tuple[int, ...],
    locator: tuple[int, ...],
) -> tuple[int, ...]:
    product = _polynomial_product(syndrome, locator)
    return tuple(
        product[index] if index < len(product) else 0
        for index in range(EVALUATOR_REGISTER_WIDTH)
    )


def _roots(locator: tuple[int, ...]) -> tuple[int, ...]:
    return tuple(
        position
        for position in range(DQI_ERROR_POSITION_COUNT)
        if _polynomial_evaluate(
            locator,
            _power(_ALPHA, -position),
        )
        == 0
    )


def _magnitudes(
    evaluator: tuple[int, ...],
    locator: tuple[int, ...],
    positions: tuple[int, ...],
) -> tuple[tuple[int, int], ...]:
    derivative = _derivative(locator)
    result = []
    for position in positions:
        point = _power(_ALPHA, -position)
        denominator = _polynomial_evaluate(derivative, point)
        if denominator == 0:
            raise ValueError("zero derivative in reference magnitude")
        magnitude = _multiply(
            _polynomial_evaluate(evaluator, point),
            _inverse(denominator),
        )
        result.append((position, magnitude))
    return tuple(result)


def _vector(errors: tuple[tuple[int, int], ...]) -> tuple[int, ...]:
    symbols = [0] * DQI_ERROR_SYMBOL_COUNT
    for position, magnitude in errors:
        symbols[position] = magnitude
    return tuple(symbols)


def _deterministic_errors(
    weight: int,
    seed: int,
) -> tuple[tuple[int, int], ...]:
    prefixes = (
        (0, 1, 4094, 2047),
        (4094, 4093, 0, 2048),
    )
    positions = list(prefixes[seed])
    candidate = 73 + seed * 1013
    while len(positions) < weight:
        position = (candidate * 137 + 29) % DQI_ERROR_POSITION_COUNT
        if position not in positions:
            positions.append(position)
        candidate += 1
    positions = positions[:weight]
    return tuple(
        (
            position,
            (
                (position * 0x129)
                ^ (seed * 0x35B)
                ^ ((index + 1) * 0x7D)
                ^ 0xA53
            )
            & _FIELD_MASK
            or 1,
        )
        for index, position in enumerate(positions)
    )


def _small_multiply(left: int, right: int) -> int:
    product = 0
    while right:
        if right & 1:
            product ^= left
        right >>= 1
        left <<= 1
        if left & 0b1000:
            left ^= _SMALL_MODULUS
    return product & _SMALL_MASK


def _small_power(base: int, exponent: int) -> int:
    result = 1
    while exponent:
        if exponent & 1:
            result = _small_multiply(result, base)
        base = _small_multiply(base, base)
        exponent >>= 1
    return result


def _small_inverse(value: int) -> int:
    if value == 0:
        raise ValueError("zero has no inverse")
    return _small_power(value, 6)


def _small_polynomial_product(
    left: tuple[int, ...],
    right: tuple[int, ...],
) -> tuple[int, ...]:
    if not left or not right:
        return ()
    result = [0] * (len(left) + len(right) - 1)
    for left_index, left_value in enumerate(left):
        for right_index, right_value in enumerate(right):
            result[left_index + right_index] ^= _small_multiply(
                left_value,
                right_value,
            )
    return tuple(result)


def _small_evaluate(polynomial: tuple[int, ...], point: int) -> int:
    value = 0
    for coefficient in reversed(polynomial):
        value = _small_multiply(value, point) ^ coefficient
    return value


def _small_syndrome(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    result = []
    for index in range(_SMALL_SYNDROME_COUNT):
        value = 0
        for position, magnitude in errors:
            value ^= _small_multiply(
                magnitude,
                _small_power(_SMALL_ALPHA, (index + 1) * position),
            )
        result.append(value)
    return tuple(result)


def _small_locator(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    locator = (1,)
    for position, magnitude in errors:
        if magnitude:
            locator = _small_polynomial_product(
                locator,
                (1, _small_power(_SMALL_ALPHA, position)),
            )
    return locator


def _small_evaluator(
    syndrome: tuple[int, ...],
    locator: tuple[int, ...],
) -> tuple[int, ...]:
    product = _small_polynomial_product(syndrome, locator)
    return tuple(
        product[index] if index < len(product) else 0
        for index in range(_SMALL_SYNDROME_COUNT)
    )


def _all_small_patterns_through_weight_two():
    yield ()
    for weight in (1, 2):
        for positions in itertools.combinations(range(_SMALL_LENGTH), weight):
            for magnitudes in itertools.product(range(1, 8), repeat=weight):
                yield tuple(zip(positions, magnitudes))


def _assert_no_partial_payload(
    test: unittest.TestCase,
    result: FullDecodeResult,
) -> None:
    test.assertIsNone(result.error_symbols)
    test.assertIsNone(result.error_positions)
    test.assertIsNone(result.position_magnitudes)
    test.assertIsNone(result.locator_polynomial)
    test.assertIsNone(result.evaluator_polynomial)


class P027AssuranceGapClosureTests(unittest.TestCase):
    def test_exhaustive_small_field_arithmetic_and_weight_two_decoder_algebra(self):
        values = range(8)
        for left in values:
            self.assertEqual(_small_multiply(left, 0), 0)
            self.assertEqual(_small_multiply(left, 1), left)
            self.assertEqual(_small_multiply(left, left ^ left), 0)
            for right in values:
                self.assertEqual(
                    _small_multiply(left, right),
                    _small_multiply(right, left),
                )
                self.assertEqual(
                    _small_multiply(left ^ right, 3),
                    _small_multiply(left, 3) ^ _small_multiply(right, 3),
                )
        alpha_cycle = tuple(_small_power(_SMALL_ALPHA, index) for index in range(7))
        self.assertEqual(len(set(alpha_cycle)), 7)
        self.assertEqual(set(alpha_cycle), set(range(1, 8)))
        for value in range(1, 8):
            self.assertEqual(_small_multiply(value, _small_inverse(value)), 1)

        seen_syndromes: dict[tuple[int, ...], tuple[tuple[int, int], ...]] = {}
        patterns_tested = 0
        for errors in _all_small_patterns_through_weight_two():
            patterns_tested += 1
            syndrome = _small_syndrome(errors)
            locator = _small_locator(errors)
            evaluator = _small_evaluator(syndrome, locator)
            positions = tuple(position for position, _ in errors)
            roots = tuple(
                position
                for position in range(_SMALL_LENGTH)
                if _small_evaluate(
                    locator,
                    _small_power(_SMALL_ALPHA, (-position) % 7),
                )
                == 0
            )
            magnitudes = []
            derivative_coefficients = [0] * max(0, len(locator) - 1)
            for exponent in range(1, len(locator), 2):
                derivative_coefficients[exponent - 1] = locator[exponent]
            derivative = tuple(derivative_coefficients)
            for position in roots:
                point = _small_power(_SMALL_ALPHA, (-position) % 7)
                denominator = _small_evaluate(derivative, point)
                self.assertNotEqual(denominator, 0)
                magnitude = _small_multiply(
                    _small_evaluate(evaluator, point),
                    _small_inverse(denominator),
                )
                magnitudes.append((position, magnitude))

            self.assertEqual(roots, positions)
            self.assertEqual(tuple(magnitudes), errors)
            reconstructed = _small_syndrome(tuple(magnitudes))
            self.assertEqual(reconstructed, syndrome)
            prior = seen_syndromes.setdefault(syndrome, errors)
            self.assertEqual(prior, errors)

        self.assertEqual(patterns_tested, 1 + 7 * 7 + 21 * 7 * 7)
        self.assertEqual(len(seen_syndromes), patterns_tested)

    def test_twelve_deterministic_production_field_vectors(self):
        vector_count = 0
        for weight in (1, 2, 5, 20, 34, 35):
            for seed in range(2):
                errors = _deterministic_errors(weight, seed)
                syndrome = _syndrome(errors)
                with self.subTest(weight=weight, seed=seed):
                    result = decode_syndrome(syndrome)
                    expected_locator = _locator(errors)
                    expected_evaluator = _evaluator(syndrome, expected_locator)
                    expected_positions = tuple(sorted(position for position, _ in errors))
                    self.assertEqual(result.status, "decoded")
                    self.assertEqual(result.syndrome, syndrome)
                    self.assertEqual(result.locator_polynomial, expected_locator)
                    self.assertEqual(result.evaluator_polynomial, expected_evaluator)
                    self.assertEqual(result.error_positions, expected_positions)
                    self.assertEqual(
                        result.position_magnitudes,
                        tuple(sorted(errors)),
                    )
                    self.assertEqual(_roots(expected_locator), expected_positions)
                    self.assertEqual(
                        _magnitudes(
                            expected_evaluator,
                            expected_locator,
                            expected_positions,
                        ),
                        tuple(sorted(errors)),
                    )
                    self.assertEqual(result.error_symbols, _vector(errors))
                    self.assertEqual(_syndrome(tuple(sorted(errors))), syndrome)
                    vector_count += 1
        self.assertEqual(vector_count, 12)

    def test_weight_36_37_and_40_inputs_fail_closed_or_have_verified_explanations(self):
        for weight in (36, 37, 40):
            errors = _deterministic_errors(weight, 0)
            syndrome = _syndrome(errors)
            result = decode_syndrome(syndrome)
            with self.subTest(weight=weight):
                if result.status == "decoded":
                    self.assertLessEqual(len(result.error_positions), 35)
                    returned_pairs = result.position_magnitudes
                    self.assertEqual(_syndrome(returned_pairs), syndrome)
                    self.assertEqual(result.error_symbols, _vector(returned_pairs))
                    self.assertLess(len(returned_pairs), weight)
                else:
                    self.assertIn(
                        result.status,
                        ("decoding_failure", "verification_failure"),
                    )
                    _assert_no_partial_payload(self, result)

    def test_expected_domain_failures_become_status_results_without_payload(self):
        syndrome = _syndrome(((17, 0xA53),))
        expected_failures = (
            ("xor_accumulate_error_locator", NoErrorLocator, "decoding_failure"),
            ("evaluate_error_locations", NoErrorLocations, "decoding_failure"),
            ("recover_error_magnitudes", NoErrorMagnitudes, "decoding_failure"),
        )
        for function_name, exception_type, expected_status in expected_failures:
            source = list(syndrome)
            snapshot = source.copy()
            with self.subTest(stage=function_name):
                with patch(
                    f"dqi_decoder.full_decoder.{function_name}",
                    side_effect=exception_type("injected expected failure"),
                ):
                    result = decode_syndrome(source)
                self.assertEqual(result.status, expected_status)
                self.assertEqual(source, snapshot)
                _assert_no_partial_payload(self, result)

    def test_builtin_exceptions_from_internal_stages_remain_visible(self):
        syndrome = _syndrome(((17, 0xA53),))
        for function_name, exception_type in (
            ("xor_accumulate_error_locator", TypeError),
            ("xor_accumulate_error_locator", ValueError),
            ("xor_accumulate_error_evaluator", TypeError),
            ("xor_accumulate_error_evaluator", ValueError),
            ("compute_dqi_syndrome", TypeError),
            ("compute_dqi_syndrome", ValueError),
        ):
            source = list(syndrome)
            snapshot = source.copy()
            with self.subTest(stage=function_name, exception=exception_type.__name__):
                with patch(
                    f"dqi_decoder.full_decoder.{function_name}",
                    side_effect=exception_type("injected internal defect"),
                ):
                    with self.assertRaisesRegex(
                        exception_type,
                        "injected internal defect",
                    ):
                        decode_syndrome(source)
                self.assertEqual(source, snapshot)

        with patch(
            "dqi_decoder.full_decoder.compute_dqi_syndrome",
            return_value=(0,) * DQI_SYNDROME_COUNT,
        ):
            mismatch = decode_syndrome(syndrome)
        self.assertEqual(mismatch.status, "verification_failure")
        _assert_no_partial_payload(self, mismatch)

    def test_s_z35_is_a_decoding_failure_without_partial_payload(self):
        syndrome = (0,) * 35 + (1,) + (0,) * 34
        result = decode_syndrome(syndrome)
        self.assertEqual(result.status, "decoding_failure")
        self.assertIn("zero constant term", result.detail)
        _assert_no_partial_payload(self, result)

    def test_internal_eea_invariant_failure_remains_visible(self):
        syndrome = _syndrome(((17, 0xA53),))
        for stage in (
            "xor_accumulate_bounded_iterative_eea",
            "xor_accumulate_error_locator",
        ):
            with self.subTest(stage=stage):
                with patch(
                    f"dqi_decoder.full_decoder.{stage}",
                    side_effect=EEAInvariantError("injected EEA invariant defect"),
                ):
                    with self.assertRaisesRegex(
                        EEAInvariantError,
                        "injected EEA invariant defect",
                    ):
                        decode_syndrome(syndrome)

    def test_invalid_reconstruction_mapping_is_verification_failure(self):
        syndrome = _syndrome(((29, 0xC35),))
        original_recovery = full_decoder.recover_error_magnitudes

        def malformed_mapping(*args):
            recovered = original_recovery(*args)
            return replace(
                recovered,
                position_magnitudes=((DQI_ERROR_SYMBOL_COUNT, 0xC35),),
            )

        with patch(
            "dqi_decoder.full_decoder.recover_error_magnitudes",
            side_effect=malformed_mapping,
        ):
            result = decode_syndrome(syndrome)
        self.assertEqual(result.status, "verification_failure")
        _assert_no_partial_payload(self, result)

    def test_unexpected_runtime_faults_remain_visible_at_each_pipeline_stage(self):
        syndrome = _syndrome(((23, 0xD51),))
        stages = (
            "xor_accumulate_bounded_iterative_eea",
            "xor_accumulate_error_locator",
            "xor_accumulate_error_evaluator",
            "evaluate_error_locations",
            "recover_error_magnitudes",
            "compute_dqi_syndrome",
        )
        for function_name in stages:
            source = list(syndrome)
            snapshot = source.copy()
            with self.subTest(stage=function_name):
                with patch(
                    f"dqi_decoder.full_decoder.{function_name}",
                    side_effect=RuntimeError(f"injected defect at {function_name}"),
                ):
                    with self.assertRaisesRegex(RuntimeError, "injected defect"):
                        decode_syndrome(source)
                self.assertEqual(source, snapshot)

    def test_validation_contract_distinguishes_invalid_and_unsupported_inputs(self):
        invalid_width = decode_syndrome((0,) * (DQI_SYNDROME_COUNT - 1))
        self.assertEqual(invalid_width.status, "invalid_input")
        _assert_no_partial_payload(self, invalid_width)

        invalid_element = decode_syndrome(
            (0,) * (DQI_SYNDROME_COUNT - 1) + (0x1000,)
        )
        self.assertEqual(invalid_element.status, "invalid_input")
        _assert_no_partial_payload(self, invalid_element)

        unsupported = decode_syndrome(iter((0,) * DQI_SYNDROME_COUNT))
        self.assertEqual(unsupported.status, "unsupported_input")
        _assert_no_partial_payload(self, unsupported)


if __name__ == "__main__":
    unittest.main()
