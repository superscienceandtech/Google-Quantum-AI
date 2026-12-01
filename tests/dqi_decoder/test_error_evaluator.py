import unittest
from unittest.mock import patch

from dqi_decoder.error_evaluator import (
    EVALUATOR_REGISTER_WIDTH,
    EVALUATOR_TRUNCATION_EXPONENT,
    MAX_EVALUATOR_PRODUCT_SCRATCH_WIDTH,
    xor_accumulate_error_evaluator,
)
from dqi_decoder.iterative_eea import (
    BoundedEEAResult,
    ZeroSyndromeTerminal,
    xor_accumulate_bounded_iterative_eea,
)
from dqi_decoder.locator_polynomial import (
    LOCATOR_REGISTER_WIDTH,
    xor_accumulate_error_locator,
)
from dqi_decoder.reversible_polynomial import (
    xor_accumulate_polynomial_multiply,
)

_FIELD_DEGREE = 12
_FIELD_MODULUS = 0x1053
_SMALL_FIELD_MODULUS = 0b111
_SYNDROME_WIDTH = 70
_RADIUS = 35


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


def _reference_evaluator(
    syndrome: tuple[int, ...],
    locator: tuple[int, ...],
) -> tuple[int, ...]:
    product = _reference_polynomial_multiply(syndrome, locator)
    return tuple(
        product[index] if index < len(product) else 0
        for index in range(EVALUATOR_REGISTER_WIDTH)
    )


def _reference_syndrome(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    syndrome = []
    for syndrome_index in range(_SYNDROME_WIDTH):
        value = 0
        for position, magnitude in errors:
            value ^= _reference_multiply(
                magnitude,
                _reference_power(2, (syndrome_index + 1) * position),
            )
        syndrome.append(value)
    return tuple(syndrome)


def _locator_for_positions(
    positions: tuple[int, ...],
) -> tuple[int, ...]:
    locator = [0] * LOCATOR_REGISTER_WIDTH
    locator[0] = 1
    degree = 0
    for position in positions:
        factor = (1, _reference_power(2, position))
        product = _reference_polynomial_multiply(
            tuple(locator[: degree + 1]),
            factor,
        )
        degree += 1
        locator[: degree + 1] = product
    return tuple(locator)


def _gf4_multiply(left: int, right: int) -> int:
    product = 0
    while right:
        if right & 1:
            product ^= left
        right >>= 1
        left <<= 1
    while product.bit_length() > 2:
        product ^= _SMALL_FIELD_MODULUS << (
            product.bit_length() - 3
        )
    return product


def _gf4_embedding() -> tuple[int, int, int, int]:
    beta = _reference_power(2, 1365)
    if _reference_multiply(beta, beta) != (beta ^ 1):
        raise AssertionError("alpha^1365 does not define the GF(4) subfield")
    return (0, 1, beta, beta ^ 1)


class ErrorEvaluatorTests(unittest.TestCase):
    def test_independent_reference_evaluator_vectors(self):
        vectors = (
            ((0x123,), (1,) + (0,) * 35),
            ((0xA53, 0x10, 0xFFF), (1, 0x17, 0) + (0,) * 33),
            (
                (0x123, 0, 0, 0, 0x456),
                (1, 0, 0xABC) + (0,) * 33,
            ),
        )
        for syndrome, locator in vectors:
            with self.subTest(syndrome_width=len(syndrome)):
                _, _, actual = xor_accumulate_error_evaluator(
                    syndrome,
                    locator,
                    (0,) * EVALUATOR_REGISTER_WIDTH,
                )
                self.assertEqual(
                    actual,
                    _reference_evaluator(syndrome, locator),
                )

    def test_truncation_keeps_degree_69_and_discards_degree_70(self):
        syndrome = (0,) * 69 + (0x123,)
        locator = (1, 0x456) + (0,) * 34
        full_product = _reference_polynomial_multiply(syndrome, locator)
        self.assertEqual(full_product[69], 0x123)
        self.assertNotEqual(full_product[70], 0)
        _, _, evaluator = xor_accumulate_error_evaluator(
            syndrome,
            locator,
            (0,) * EVALUATOR_REGISTER_WIDTH,
        )
        self.assertEqual(evaluator[69], 0x123)
        self.assertEqual(len(evaluator), EVALUATOR_TRUNCATION_EXPONENT)
        self.assertEqual(evaluator, _reference_evaluator(syndrome, locator))

    def test_coefficient_order_and_constant_term_convention(self):
        syndrome = (0x321, 0x456, 0x789)
        locator = (1, 0xABC, 0) + (0,) * 33
        _, _, evaluator = xor_accumulate_error_evaluator(
            syndrome,
            locator,
            (0,) * EVALUATOR_REGISTER_WIDTH,
        )
        self.assertEqual(evaluator[0], syndrome[0])
        self.assertEqual(
            evaluator[1],
            syndrome[1] ^ _reference_multiply(syndrome[0], locator[1]),
        )
        self.assertEqual(evaluator, _reference_evaluator(syndrome, locator))

    def test_maximum_width_inputs_and_locator_degree(self):
        syndrome = tuple(
            ((index * 0x127) ^ (0x35 + index)) & 0xFFF
            for index in range(_SYNDROME_WIDTH)
        )
        locator_values = [0] * LOCATOR_REGISTER_WIDTH
        locator_values[0] = 1
        locator_values[_RADIUS] = 0xA53
        locator = tuple(locator_values)
        _, _, evaluator = xor_accumulate_error_evaluator(
            syndrome,
            locator,
            (0,) * EVALUATOR_REGISTER_WIDTH,
        )
        self.assertEqual(len(syndrome), _SYNDROME_WIDTH)
        self.assertEqual(len(locator), LOCATOR_REGISTER_WIDTH)
        self.assertEqual(locator[-1], 0xA53)
        self.assertEqual(
            evaluator,
            _reference_evaluator(syndrome, locator),
        )

    def test_exact_target_width_is_required(self):
        syndrome = (1,)
        locator = (1,) + (0,) * (LOCATOR_REGISTER_WIDTH - 1)
        for width in (
            EVALUATOR_REGISTER_WIDTH - 1,
            EVALUATOR_REGISTER_WIDTH + 1,
        ):
            with self.subTest(width=width), self.assertRaises(ValueError):
                xor_accumulate_error_evaluator(
                    syndrome,
                    locator,
                    (0,) * width,
                )

    def test_inputs_are_preserved(self):
        syndrome = (0x123, 0xABC, 0, 0xFFF)
        locator = (1, 0x456) + (0,) * 34
        target = (0xA53,) * EVALUATOR_REGISTER_WIDTH
        original_syndrome = syndrome
        original_locator = locator
        original_target = target
        returned_syndrome, returned_locator, updated_target = (
            xor_accumulate_error_evaluator(syndrome, locator, target)
        )
        self.assertEqual(returned_syndrome, original_syndrome)
        self.assertEqual(returned_locator, original_locator)
        self.assertEqual(target, original_target)
        self.assertNotEqual(updated_target, target)

    def test_zero_initialized_target_accumulates_evaluator(self):
        syndrome = (0x17C, 0x5A1, 0, 0xABC)
        locator = (1, 0x123, 0x456) + (0,) * 33
        _, _, actual = xor_accumulate_error_evaluator(
            syndrome,
            locator,
            (0,) * EVALUATOR_REGISTER_WIDTH,
        )
        self.assertEqual(actual, _reference_evaluator(syndrome, locator))

    def test_nonzero_target_uses_xor_accumulation(self):
        syndrome = (0x17C, 0x5A1, 0, 0xABC)
        locator = (1, 0x123, 0x456) + (0,) * 33
        target = tuple(
            (index * 73 + 0x35) & 0xFFF
            for index in range(EVALUATOR_REGISTER_WIDTH)
        )
        _, _, actual = xor_accumulate_error_evaluator(
            syndrome,
            locator,
            target,
        )
        expected = tuple(
            target[index] ^ _reference_evaluator(syndrome, locator)[index]
            for index in range(EVALUATOR_REGISTER_WIDTH)
        )
        self.assertEqual(actual, expected)

    def test_repeated_application_restores_preinitialized_target(self):
        syndrome = (0xABC, 0x321)
        locator = (1, 0x456) + (0,) * 34
        target = tuple(
            (index * 31 + 7) & 0xFFF
            for index in range(EVALUATOR_REGISTER_WIDTH)
        )
        _, _, once = xor_accumulate_error_evaluator(
            syndrome,
            locator,
            target,
        )
        _, _, twice = xor_accumulate_error_evaluator(
            syndrome,
            locator,
            once,
        )
        self.assertEqual(twice, target)

    def test_full_product_scratch_is_uncomputed(self):
        syndrome = (0x123, 0, 0x456)
        locator = (1, 0xABC) + (0,) * 34
        with patch(
            "dqi_decoder.error_evaluator.xor_accumulate_polynomial_multiply",
            wraps=xor_accumulate_polynomial_multiply,
        ) as multiply_spy:
            xor_accumulate_error_evaluator(
                syndrome,
                locator,
                (0,) * EVALUATOR_REGISTER_WIDTH,
            )

        self.assertEqual(multiply_spy.call_count, 2)
        compute_call, clear_call = multiply_spy.call_args_list
        product = xor_accumulate_polynomial_multiply(
            *compute_call.args
        )[2]
        self.assertEqual(len(product), len(syndrome) + len(locator) - 1)
        self.assertLessEqual(len(product), MAX_EVALUATOR_PRODUCT_SCRATCH_WIDTH)
        self.assertEqual(clear_call.args[2], product)
        self.assertEqual(
            xor_accumulate_polynomial_multiply(*clear_call.args)[2],
            (0,) * len(product),
        )

    def test_invalid_syndrome_registers_are_rejected(self):
        locator = (1,) + (0,) * (LOCATOR_REGISTER_WIDTH - 1)
        target = (0,) * EVALUATOR_REGISTER_WIDTH
        invalid_inputs = (
            (None, TypeError),
            ((), ValueError),
            ((0,) * 70, ValueError),
            ((1,) * 71, ValueError),
            ((True,), TypeError),
            ((0x1000,), ValueError),
        )
        for syndrome, error_type in invalid_inputs:
            with self.subTest(syndrome=syndrome), self.assertRaises(error_type):
                xor_accumulate_error_evaluator(syndrome, locator, target)

    def test_invalid_locator_registers_are_rejected(self):
        syndrome = (1,)
        target = (0,) * EVALUATOR_REGISTER_WIDTH
        invalid_inputs = (
            (None, TypeError),
            ((1,) * 35, ValueError),
            ((1,) * 37, ValueError),
            ((0,) * LOCATOR_REGISTER_WIDTH, ValueError),
            ((0, 1) + (0,) * 34, ValueError),
            ((1, 0x1000) + (0,) * 34, ValueError),
            ((1, True) + (0,) * 34, TypeError),
        )
        for locator, error_type in invalid_inputs:
            with self.subTest(locator=locator), self.assertRaises(error_type):
                xor_accumulate_error_evaluator(
                    syndrome,
                    locator,
                    target,
                )

    def test_zero_syndrome_terminal_remains_outside_evaluator_path(self):
        terminal = xor_accumulate_bounded_iterative_eea((0,) * _SYNDROME_WIDTH)
        self.assertIsInstance(terminal, ZeroSyndromeTerminal)
        locator = (1,) + (0,) * (LOCATOR_REGISTER_WIDTH - 1)
        with self.assertRaisesRegex(ValueError, "zero-syndrome terminal"):
            xor_accumulate_error_evaluator(
                terminal,
                locator,
                (0,) * EVALUATOR_REGISTER_WIDTH,
            )
        with self.assertRaisesRegex(ValueError, "zero syndrome"):
            xor_accumulate_error_evaluator(
                (0,) * _SYNDROME_WIDTH,
                locator,
                (0,) * EVALUATOR_REGISTER_WIDTH,
            )

    def test_zero_evaluator_is_impossible_for_valid_nonzero_inputs(self):
        syndrome = (0,) * 69 + (0x321,)
        locator = (1,) + (0,) * 35
        _, _, evaluator = xor_accumulate_error_evaluator(
            syndrome,
            locator,
            (0,) * EVALUATOR_REGISTER_WIDTH,
        )
        self.assertNotEqual(evaluator, (0,) * EVALUATOR_REGISTER_WIDTH)

    def test_impossible_zero_evaluator_fails_before_target_accumulation(self):
        syndrome = (0x321,)
        locator = (1,) + (0,) * 35
        target = (0xA53,) * EVALUATOR_REGISTER_WIDTH
        with patch(
            "dqi_decoder.error_evaluator.xor_accumulate_polynomial_multiply",
            return_value=(
                syndrome,
                locator,
                (0,) * (len(syndrome) + len(locator) - 1),
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "zero evaluator"):
                xor_accumulate_error_evaluator(syndrome, locator, target)
        self.assertEqual(target, (0xA53,) * EVALUATOR_REGISTER_WIDTH)

    def test_regression_against_p020_and_p021_contracts(self):
        errors = ((2, 0x5A1), (9, 0x17C), (30, 0xABC))
        syndrome = _reference_syndrome(errors)
        eea_result = xor_accumulate_bounded_iterative_eea(syndrome)
        self.assertIsInstance(eea_result, BoundedEEAResult)
        locator_target = (0,) * LOCATOR_REGISTER_WIDTH
        preserved_result, locator = xor_accumulate_error_locator(
            eea_result,
            locator_target,
        )
        self.assertIs(preserved_result, eea_result)
        self.assertEqual(
            locator,
            _locator_for_positions(tuple(position for position, _ in errors)),
        )
        _, _, evaluator = xor_accumulate_error_evaluator(
            syndrome,
            locator,
            (0,) * EVALUATOR_REGISTER_WIDTH,
        )
        self.assertEqual(
            evaluator,
            _reference_evaluator(syndrome, locator),
        )
        zero_terminal = xor_accumulate_bounded_iterative_eea(
            (0,) * _SYNDROME_WIDTH
        )
        self.assertEqual(zero_terminal.terminal_outcome, "no_error")
        with self.assertRaises(ValueError):
            xor_accumulate_error_evaluator(
                zero_terminal,
                locator,
                (0,) * EVALUATOR_REGISTER_WIDTH,
            )

    def test_gf4_domain_exhaustively_checks_low_degree_evaluator_map(self):
        embedding = _gf4_embedding()
        state_count = 0
        for small_syndrome in range(1, 4):
            syndrome_value = embedding[small_syndrome]
            for small_locator_coefficient in range(4):
                locator_coefficient = embedding[small_locator_coefficient]
                locator = (
                    1,
                    locator_coefficient,
                ) + (0,) * (LOCATOR_REGISTER_WIDTH - 2)
                for small_target_0 in range(4):
                    target_0 = embedding[small_target_0]
                    for small_target_1 in range(4):
                        target_1 = embedding[small_target_1]
                        target = (target_0, target_1) + (
                            0,
                        ) * (EVALUATOR_REGISTER_WIDTH - 2)
                        _, _, actual = xor_accumulate_error_evaluator(
                            (syndrome_value,),
                            locator,
                            target,
                        )
                        expected_0 = target_0 ^ syndrome_value
                        expected_1 = target_1 ^ _reference_multiply(
                            syndrome_value,
                            locator_coefficient,
                        )
                        self.assertEqual(
                            actual,
                            (expected_0, expected_1)
                            + (0,) * (EVALUATOR_REGISTER_WIDTH - 2),
                        )
                        self.assertEqual(
                            expected_1,
                            embedding[
                                small_target_1
                                ^ _gf4_multiply(
                                    small_syndrome,
                                    small_locator_coefficient,
                                )
                            ],
                        )
                        state_count += 1
        self.assertEqual(state_count, 192)


if __name__ == "__main__":
    unittest.main()
