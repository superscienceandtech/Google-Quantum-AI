import unittest
from dataclasses import replace
from unittest.mock import patch

from dqi_decoder import (
    DQI_ERROR_SYMBOL_COUNT,
    DQI_SYNDROME_COUNT,
)
from dqi_decoder.error_evaluator import EVALUATOR_REGISTER_WIDTH
from dqi_decoder.error_locations import (
    DQI_ERROR_POSITION_COUNT,
    NoErrorLocations,
)
from dqi_decoder import full_decoder
from dqi_decoder.full_decoder import FullDecodeResult, decode_syndrome
from dqi_decoder.iterative_eea import ZeroSyndromeTerminal
from dqi_decoder.locator_polynomial import LOCATOR_REGISTER_WIDTH
from dqi_decoder.syndrome import compute_dqi_syndrome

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


def _independent_syndrome(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    result = []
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
        result.append(value)
    return tuple(result)


def _error_vector(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    vector = [0] * DQI_ERROR_SYMBOL_COUNT
    for position, magnitude in errors:
        vector[position] = magnitude
    return tuple(vector)


def _pattern(weight: int) -> tuple[tuple[int, int], ...]:
    if weight == 1:
        return ((4094, 0xABC),)
    if weight == 2:
        return ((0, 0x123), (4094, 0xABC))
    if weight == 5:
        return ((0, 0x53), (2, 0xABC), (70, 0xFFF), (2047, 0x321), (4094, 0x127))
    if weight == 35:
        return tuple(
            (position, ((position * 0x127) ^ 0x35) & 0xFFF or 1)
            for position in range(35)
        )
    raise AssertionError(f"unsupported test weight: {weight}")


def _assert_no_partial_payload(
    test: unittest.TestCase,
    result: FullDecodeResult,
) -> None:
    test.assertIsNone(result.error_symbols)
    test.assertIsNone(result.error_positions)
    test.assertIsNone(result.position_magnitudes)
    test.assertIsNone(result.locator_polynomial)
    test.assertIsNone(result.evaluator_polynomial)


class FullDecoderTests(unittest.TestCase):
    def assert_decodes_errors(self, errors: tuple[tuple[int, int], ...]) -> FullDecodeResult:
        expected_syndrome = _independent_syndrome(errors)
        original_errors = tuple(errors)

        result = decode_syndrome(expected_syndrome)

        self.assertEqual(result.status, "decoded")
        self.assertEqual(result.syndrome, expected_syndrome)
        self.assertEqual(result.error_symbols, _error_vector(errors))
        self.assertEqual(
            result.error_positions,
            tuple(sorted(position for position, _ in errors)),
        )
        self.assertEqual(
            result.position_magnitudes,
            tuple(sorted(errors)),
        )
        self.assertEqual(len(result.locator_polynomial), LOCATOR_REGISTER_WIDTH)
        self.assertEqual(len(result.evaluator_polynomial), EVALUATOR_REGISTER_WIDTH)
        self.assertEqual(
            _independent_syndrome(result.position_magnitudes),
            expected_syndrome,
        )
        self.assertEqual(
            compute_dqi_syndrome(result.error_symbols),
            expected_syndrome,
        )
        self.assertEqual(errors, original_errors)
        return result

    def test_zero_error_pattern_routes_through_p020_without_stage_outputs(self):
        zero_error = (0,) * DQI_ERROR_SYMBOL_COUNT
        syndrome = _independent_syndrome(())
        self.assertEqual(syndrome, (0,) * DQI_SYNDROME_COUNT)
        with (
            patch("dqi_decoder.full_decoder.xor_accumulate_error_locator") as locator,
            patch("dqi_decoder.full_decoder.xor_accumulate_error_evaluator") as evaluator,
            patch("dqi_decoder.full_decoder.evaluate_error_locations") as locations,
            patch("dqi_decoder.full_decoder.recover_error_magnitudes") as magnitudes,
        ):
            result = decode_syndrome(syndrome)
        self.assertEqual(result.status, "no_error")
        self.assertEqual(result.syndrome, syndrome)
        _assert_no_partial_payload(self, result)
        locator.assert_not_called()
        evaluator.assert_not_called()
        locations.assert_not_called()
        magnitudes.assert_not_called()
        self.assertEqual(sum(value != 0 for value in zero_error), 0)

    def test_single_errors_at_first_interior_and_last_positions(self):
        for error in (
            (0, 1),
            (137, 0xA53),
            (DQI_ERROR_POSITION_COUNT - 1, 0xFFF),
        ):
            with self.subTest(position=error[0]):
                self.assert_decodes_errors((error,))

    def test_two_and_multiple_errors_with_boundary_positions(self):
        self.assert_decodes_errors(_pattern(2))
        self.assert_decodes_errors(_pattern(5))

    def test_maximum_supported_weight_35(self):
        self.assert_decodes_errors(_pattern(35))

    def test_reordering_equivalent_sparse_errors_is_deterministic(self):
        errors = _pattern(5)
        first = self.assert_decodes_errors(errors)
        second = self.assert_decodes_errors(tuple(reversed(errors)))
        self.assertEqual(first, second)
        self.assertEqual(first.error_positions, tuple(sorted(p for p, _ in errors)))

    def test_repeated_execution_returns_identical_result(self):
        syndrome = _independent_syndrome(_pattern(2))
        first = decode_syndrome(syndrome)
        second = decode_syndrome(syndrome)
        self.assertEqual(first, second)

    def test_list_syndrome_input_is_not_mutated(self):
        source = list(_independent_syndrome(((23, 0xD51),)))
        snapshot = source.copy()
        result = decode_syndrome(source)
        self.assertEqual(result.status, "decoded")
        self.assertEqual(source, snapshot)

    def test_invalid_width_and_field_element_are_classified(self):
        short = decode_syndrome((0,) * (DQI_SYNDROME_COUNT - 1))
        self.assertEqual(short.status, "invalid_input")
        _assert_no_partial_payload(self, short)

        malformed = (0,) * (DQI_SYNDROME_COUNT - 1) + (4096,)
        invalid_element = decode_syndrome(malformed)
        self.assertEqual(invalid_element.status, "invalid_input")
        _assert_no_partial_payload(self, invalid_element)

    def test_unsupported_input_representation_is_distinct(self):
        for unsupported in (None, "0" * DQI_SYNDROME_COUNT, iter((0,))):
            with self.subTest(type=type(unsupported).__name__):
                result = decode_syndrome(unsupported)
                self.assertEqual(result.status, "unsupported_input")
                _assert_no_partial_payload(self, result)

    def test_uncorrectable_sample_never_returns_unverified_success(self):
        errors = tuple(
            (position, ((position * 0x127) ^ 0x35) & 0xFFF or 1)
            for position in range(36)
        )
        syndrome = _independent_syndrome(errors)
        result = decode_syndrome(syndrome)
        if result.status == "decoded":
            self.assertLessEqual(len(result.error_positions), 35)
            self.assertEqual(
                _independent_syndrome(result.position_magnitudes),
                syndrome,
            )
            self.assertEqual(
                compute_dqi_syndrome(result.error_symbols),
                syndrome,
            )
        else:
            self.assertIn(
                result.status,
                ("decoding_failure", "verification_failure"),
            )
            _assert_no_partial_payload(self, result)

    def test_corrupted_evaluator_is_a_verification_failure_without_partial_output(self):
        errors = ((3, 0x321),)
        syndrome = _independent_syndrome(errors)
        original = full_decoder.xor_accumulate_error_evaluator

        def corrupt_evaluator(*args):
            preserved_syndrome, preserved_locator, target = original(*args)
            return preserved_syndrome, preserved_locator, (target[0] ^ 1,) + target[1:]

        with patch(
            "dqi_decoder.full_decoder.xor_accumulate_error_evaluator",
            side_effect=corrupt_evaluator,
        ):
            result = decode_syndrome(syndrome)
        self.assertEqual(result.status, "verification_failure")
        _assert_no_partial_payload(self, result)

    def test_repeated_or_incomplete_roots_are_decoding_failure(self):
        syndrome = _independent_syndrome(((8, 0xABC),))
        with patch(
            "dqi_decoder.full_decoder.evaluate_error_locations",
            side_effect=NoErrorLocations("injected incomplete roots"),
        ):
            result = decode_syndrome(syndrome)
        self.assertEqual(result.status, "decoding_failure")
        _assert_no_partial_payload(self, result)

    def test_final_syndrome_mismatch_is_verification_failure(self):
        syndrome = _independent_syndrome(((16, 0xA53),))
        with patch(
            "dqi_decoder.full_decoder.compute_dqi_syndrome",
            return_value=(0,) * DQI_SYNDROME_COUNT,
        ):
            result = decode_syndrome(syndrome)
        self.assertEqual(result.status, "verification_failure")
        _assert_no_partial_payload(self, result)

    def test_corrupted_magnitude_mapping_is_verification_failure(self):
        errors = ((31, 0x95A),)
        syndrome = _independent_syndrome(errors)
        original_recovery = full_decoder.recover_error_magnitudes

        def duplicate_position(*args):
            recovered = original_recovery(*args)
            return replace(
                recovered,
                position_magnitudes=(
                    *recovered.position_magnitudes,
                    recovered.position_magnitudes[0],
                ),
            )

        with patch(
            "dqi_decoder.full_decoder.recover_error_magnitudes",
            side_effect=duplicate_position,
        ):
            result = decode_syndrome(syndrome)
        self.assertEqual(result.status, "verification_failure")
        _assert_no_partial_payload(self, result)

    def test_p020_terminal_type_remains_distinct(self):
        terminal = ZeroSyndromeTerminal((0,) * DQI_SYNDROME_COUNT)
        self.assertEqual(terminal.terminal_outcome, "no_error")
        result = decode_syndrome(terminal.input_syndrome)
        self.assertEqual(result.status, "no_error")

    def test_result_contract_is_immutable(self):
        result = self.assert_decodes_errors(((5, 0xF01),))
        with self.assertRaises((AttributeError, TypeError)):
            result.status = "no_error"


if __name__ == "__main__":
    unittest.main()
