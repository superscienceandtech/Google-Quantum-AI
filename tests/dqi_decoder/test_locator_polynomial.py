import unittest
from dataclasses import replace
from unittest.mock import patch

from dqi_decoder.iterative_eea import (
    BoundedEEAResult,
    EEAInvariantError,
    EEAState,
    ZeroSyndromeTerminal,
    xor_accumulate_bounded_iterative_eea,
)
from dqi_decoder.locator_polynomial import (
    LOCATOR_REGISTER_WIDTH,
    NoErrorLocator,
    xor_accumulate_error_locator,
)
from dqi_decoder.reversible_primitives import (
    xor_accumulate_inverse,
    xor_accumulate_multiply,
)

_FIELD_DEGREE = 12
_FIELD_MODULUS = 0x1053
_SYNDROME_WIDTH = 70
_RADIUS = 35


def _reference_multiply(left: int, right: int) -> int:
    product = 0
    while right:
        if right & 1:
            product ^= left
        right >>= 1
        left <<= 1
        if left & (1 << _FIELD_DEGREE):
            left ^= _FIELD_MODULUS
    return product & ((1 << _FIELD_DEGREE) - 1)


def _reference_power(base: int, exponent: int) -> int:
    result = 1
    while exponent:
        if exponent & 1:
            result = _reference_multiply(result, base)
        base = _reference_multiply(base, base)
        exponent >>= 1
    return result


def _reference_syndrome(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    return tuple(
        _xor(
            _reference_multiply(
                magnitude,
                _reference_power(2, (syndrome_index + 1) * position),
            )
            for position, magnitude in errors
        )
        for syndrome_index in range(_SYNDROME_WIDTH)
    )


def _xor(values) -> int:
    result = 0
    for value in values:
        result ^= value
    return result


def _reference_polynomial_multiply(
    left: tuple[int, ...],
    right: tuple[int, ...],
) -> tuple[int, ...]:
    result = [0] * (len(left) + len(right) - 1)
    for left_index, left_value in enumerate(left):
        for right_index, right_value in enumerate(right):
            result[left_index + right_index] ^= _reference_multiply(
                left_value,
                right_value,
            )
    while result and result[-1] == 0:
        result.pop()
    return tuple(result)


def _reference_locator(positions: tuple[int, ...]) -> tuple[int, ...]:
    locator = (1,)
    for position in positions:
        locator = _reference_polynomial_multiply(
            locator,
            (1, _reference_power(2, position)),
        )
    return locator


def _padded(polynomial: tuple[int, ...]) -> tuple[int, ...]:
    return polynomial + (0,) * (LOCATOR_REGISTER_WIDTH - len(polynomial))


def _xor_registers(
    left: tuple[int, ...],
    right: tuple[int, ...],
) -> tuple[int, ...]:
    return tuple(
        left_value ^ right_value
        for left_value, right_value in zip(left, right)
    )


def _case_errors(weight: int) -> tuple[tuple[int, int], ...]:
    return tuple(
        (position, ((0x127 * (position + 1)) ^ (0x35 + position)) & 0xFFF or 1)
        for position in range(weight)
    )


def _result_for_errors(
    errors: tuple[tuple[int, int], ...],
) -> BoundedEEAResult:
    return xor_accumulate_bounded_iterative_eea(
        _reference_syndrome(errors)
    )


class LocatorPolynomialTests(unittest.TestCase):
    def test_independent_locator_vectors_match_eea_mapping(self):
        for weight in (1, 2, _RADIUS):
            errors = _case_errors(weight)
            expected_locator = _reference_locator(
                tuple(position for position, _ in errors)
            )
            with self.subTest(weight=weight):
                eea_result = _result_for_errors(errors)
                self.assertIsInstance(eea_result, BoundedEEAResult)
                original_result, actual = xor_accumulate_error_locator(
                    eea_result,
                    (0,) * LOCATOR_REGISTER_WIDTH,
                )
                self.assertIs(original_result, eea_result)
                self.assertEqual(actual, _padded(expected_locator))

    def test_coefficient_order_is_low_degree_first(self):
        eea_result = _result_for_errors(((0, 0x123), (1, 0x456)))
        _, locator = xor_accumulate_error_locator(
            eea_result,
            (0,) * LOCATOR_REGISTER_WIDTH,
        )
        self.assertEqual(locator[:3], (1, 1 ^ 2, 2))
        self.assertEqual(locator[3:], (0,) * (LOCATOR_REGISTER_WIDTH - 3))

    def test_degree_bound_reaches_but_does_not_exceed_decoding_radius(self):
        eea_result = _result_for_errors(_case_errors(_RADIUS))
        _, locator = xor_accumulate_error_locator(
            eea_result,
            (0,) * LOCATOR_REGISTER_WIDTH,
        )
        locator_degree = next(
            index
            for index in range(len(locator) - 1, -1, -1)
            if locator[index]
        )
        self.assertEqual(locator_degree, _RADIUS)

    def test_target_width_must_be_exact(self):
        eea_result = _result_for_errors(_case_errors(1))
        for width in (LOCATOR_REGISTER_WIDTH - 1, LOCATOR_REGISTER_WIDTH + 1):
            with self.subTest(width=width), self.assertRaises(ValueError):
                xor_accumulate_error_locator(eea_result, (0,) * width)

    def test_inputs_are_preserved(self):
        eea_result = _result_for_errors(_case_errors(2))
        original_registers = eea_result.final_state.as_registers()
        target = (0xA5,) * LOCATOR_REGISTER_WIDTH
        original_target = target
        preserved_result, updated_target = xor_accumulate_error_locator(
            eea_result,
            target,
        )
        self.assertIs(preserved_result, eea_result)
        self.assertEqual(
            preserved_result.final_state.as_registers(),
            original_registers,
        )
        self.assertIs(target, original_target)
        self.assertEqual(target, original_target)
        self.assertNotEqual(updated_target, target)

    def test_zero_initialized_target_accumulates_locator(self):
        errors = ((3, 0x5A1), (12, 0x17C))
        _, actual = xor_accumulate_error_locator(
            _result_for_errors(errors),
            (0,) * LOCATOR_REGISTER_WIDTH,
        )
        self.assertEqual(actual, _padded(_reference_locator((3, 12))))

    def test_nonzero_target_uses_xor_accumulation(self):
        errors = ((0, 0x123), (4, 0xABC))
        target = tuple(
            (index * 37 + 9) & 0xFFF
            for index in range(LOCATOR_REGISTER_WIDTH)
        )
        _, actual = xor_accumulate_error_locator(
            _result_for_errors(errors),
            target,
        )
        self.assertEqual(
            actual,
            _xor_registers(target, _padded(_reference_locator((0, 4)))),
        )

    def test_repeated_application_restores_preinitialized_target(self):
        eea_result = _result_for_errors(_case_errors(3))
        target = tuple(
            (index * 19 + 3) & 0xFFF
            for index in range(LOCATOR_REGISTER_WIDTH)
        )
        _, once = xor_accumulate_error_locator(eea_result, target)
        _, twice = xor_accumulate_error_locator(eea_result, once)
        self.assertEqual(twice, target)

    def test_inverse_and_product_scratch_are_uncomputed(self):
        eea_result = _result_for_errors(_case_errors(2))
        with (
            patch(
                "dqi_decoder.locator_polynomial.xor_accumulate_multiply",
                wraps=xor_accumulate_multiply,
            ) as multiply_spy,
            patch(
                "dqi_decoder.locator_polynomial.xor_accumulate_inverse",
                wraps=xor_accumulate_inverse,
            ) as inverse_spy,
        ):
            xor_accumulate_error_locator(
                eea_result,
                (0,) * LOCATOR_REGISTER_WIDTH,
            )

        calls = multiply_spy.call_args_list
        self.assertEqual(len(calls), 2 * LOCATOR_REGISTER_WIDTH)
        for compute_call, clear_call in zip(
            calls[:LOCATOR_REGISTER_WIDTH],
            calls[LOCATOR_REGISTER_WIDTH:],
        ):
            computed_value = xor_accumulate_multiply(
                *compute_call.args
            )[2]
            self.assertEqual(clear_call.args[2], computed_value)
            self.assertEqual(
                xor_accumulate_multiply(*clear_call.args)[2],
                0,
            )
        inverse_calls = inverse_spy.call_args_list
        self.assertEqual(len(inverse_calls), 2)
        inverse_value = xor_accumulate_inverse(*inverse_calls[0].args)[1]
        self.assertEqual(inverse_calls[1].args[1], inverse_value)
        self.assertEqual(
            xor_accumulate_inverse(*inverse_calls[1].args)[1],
            0,
        )

    def test_invalid_eea_state_is_rejected(self):
        eea_result = _result_for_errors(_case_errors(2))
        final_state = eea_result.final_state
        corrupted = replace(
            final_state,
            t1=final_state.t1[:-1] + (final_state.t1[-1] ^ 1,),
        )
        invalid_result = replace(eea_result, final_state=corrupted)
        with self.assertRaises(EEAInvariantError):
            xor_accumulate_error_locator(
                invalid_result,
                (0,) * LOCATOR_REGISTER_WIDTH,
            )

    def test_unsupported_eea_bounds_are_rejected(self):
        eea_result = _result_for_errors(_case_errors(1))
        invalid_result = replace(eea_result, threshold=_RADIUS - 1)
        with self.assertRaises(EEAInvariantError):
            xor_accumulate_error_locator(
                invalid_result,
                (0,) * LOCATOR_REGISTER_WIDTH,
            )

    def test_zero_syndrome_terminal_has_no_locator(self):
        terminal = xor_accumulate_bounded_iterative_eea((0,) * _SYNDROME_WIDTH)
        self.assertIsInstance(terminal, ZeroSyndromeTerminal)
        with self.assertRaisesRegex(NoErrorLocator, "no locator"):
            xor_accumulate_error_locator(
                terminal,
                (0,) * LOCATOR_REGISTER_WIDTH,
            )

    def test_invalid_eea_input_is_rejected(self):
        with self.assertRaises(TypeError):
            xor_accumulate_error_locator(
                object(),
                (0,) * LOCATOR_REGISTER_WIDTH,
            )

    def test_zero_constant_locator_coefficient_is_rejected(self):
        eea_result = _result_for_errors(_case_errors(1))
        final_state = eea_result.final_state
        invalid_final_state = replace(
            final_state,
            t1=(0,) + final_state.t1[1:],
        )
        invalid_result = replace(eea_result, final_state=invalid_final_state)
        with self.assertRaises(EEAInvariantError):
            xor_accumulate_error_locator(
                invalid_result,
                (0,) * LOCATOR_REGISTER_WIDTH,
            )


if __name__ == "__main__":
    unittest.main()
