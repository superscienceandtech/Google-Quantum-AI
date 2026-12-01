"""Independent production-field differential checks for DQI P033."""

import random
import unittest

from dqi_decoder.field import (
    FIELD_SIZE,
    add,
    inverse,
    multiply,
    power,
    validate_element,
)
from dqi_decoder.full_decoder import FullDecodeResult, decode_syndrome
from dqi_decoder.iterative_eea import xor_accumulate_bounded_iterative_eea
from dqi_decoder.polynomial import (
    add_polynomials,
    divide_polynomials,
    evaluate_polynomial,
    formal_derivative,
    multiply_polynomials,
    normalize,
)
from dqi_decoder.reversible_primitives import (
    xor_accumulate_add,
    xor_accumulate_inverse,
    xor_accumulate_multiply,
    xor_accumulate_square,
)
from dqi_decoder.syndrome import (
    DQI_ERROR_SYMBOL_COUNT,
    DQI_SYNDROME_COUNT,
    compute_dqi_syndrome,
)

_FIELD_MODULUS = 0x1053
_FIELD_DEGREE = 12
_FIELD_MASK = FIELD_SIZE - 1
_ALPHA = 2
_LOCATOR_WIDTH = 36
_EEA_THRESHOLD = 35
_PATTERN_SEEDS = (0xD033, 0xD134)
_FIELD_SAMPLE_SEED = 0xA033
_POLYNOMIAL_SEED = 0xB033
_ARBITRARY_SEED = 0xC033


def _ref_multiply(left: int, right: int) -> int:
    product = 0
    while right:
        if right & 1:
            product ^= left
        left <<= 1
        right >>= 1
    while product.bit_length() > _FIELD_DEGREE:
        product ^= _FIELD_MODULUS << (
            product.bit_length() - _FIELD_DEGREE - 1
        )
    return product


def _ref_power(base: int, exponent: int) -> int:
    if exponent < 0:
        base = _ref_inverse(base)
        exponent = -exponent
    result = 1
    factor = base
    while exponent:
        if exponent & 1:
            result = _ref_multiply(result, factor)
        exponent >>= 1
        if exponent:
            factor = _ref_multiply(factor, factor)
    return result


def _ref_inverse(value: int) -> int:
    if value == 0:
        raise ValueError("zero has no field inverse")
    return _ref_power(value, FIELD_SIZE - 2)


def _trim(coefficients: list[int] | tuple[int, ...]) -> tuple[int, ...]:
    result = list(coefficients)
    while result and result[-1] == 0:
        result.pop()
    return tuple(result)


def _ref_add_polynomials(
    left: tuple[int, ...],
    right: tuple[int, ...],
) -> tuple[int, ...]:
    width = max(len(left), len(right))
    return _trim(
        [
            (left[index] if index < len(left) else 0)
            ^ (right[index] if index < len(right) else 0)
            for index in range(width)
        ]
    )


def _ref_multiply_polynomials(
    left: tuple[int, ...],
    right: tuple[int, ...],
) -> tuple[int, ...]:
    if not left or not right:
        return ()
    result = [0] * (len(left) + len(right) - 1)
    for left_index, left_value in enumerate(left):
        for right_index, right_value in enumerate(right):
            result[left_index + right_index] ^= _ref_multiply(
                left_value,
                right_value,
            )
    return _trim(result)


def _ref_divide_polynomials(
    dividend: tuple[int, ...],
    divisor: tuple[int, ...],
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    remainder = list(_trim(dividend))
    divisor = _trim(divisor)
    if not divisor:
        raise ZeroDivisionError("polynomial divisor is zero")
    quotient = [0] * max(0, len(remainder) - len(divisor) + 1)
    inverse_leading = _ref_inverse(divisor[-1])
    while remainder and len(remainder) >= len(divisor):
        shift = len(remainder) - len(divisor)
        factor = _ref_multiply(remainder[-1], inverse_leading)
        quotient[shift] = factor
        for index, coefficient in enumerate(divisor):
            remainder[shift + index] ^= _ref_multiply(factor, coefficient)
        while remainder and remainder[-1] == 0:
            remainder.pop()
    return _trim(quotient), tuple(remainder)


def _ref_evaluate(polynomial: tuple[int, ...], point: int) -> int:
    value = 0
    for coefficient in reversed(polynomial):
        value = _ref_multiply(value, point) ^ coefficient
    return value


def _ref_derivative(polynomial: tuple[int, ...]) -> tuple[int, ...]:
    derivative = [0] * max(0, len(polynomial) - 1)
    for exponent in range(1, len(polynomial), 2):
        derivative[exponent - 1] = polynomial[exponent]
    return _trim(derivative)


def _ref_syndrome(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    return tuple(
        _xor(
            _ref_multiply(
                magnitude,
                _ref_power(_ALPHA, (syndrome_index + 1) * position),
            )
            for position, magnitude in errors
        )
        for syndrome_index in range(DQI_SYNDROME_COUNT)
    )


def _xor(values) -> int:
    result = 0
    for value in values:
        result ^= value
    return result


def _reference_locator(
    errors: tuple[tuple[int, int], ...],
) -> tuple[int, ...]:
    locator = (1,)
    for position, magnitude in errors:
        if magnitude:
            locator = _ref_multiply_polynomials(
                locator,
                (1, _ref_power(_ALPHA, position)),
            )
    return locator + (0,) * (_LOCATOR_WIDTH - len(locator))


def _reference_evaluator(
    syndrome: tuple[int, ...],
    locator: tuple[int, ...],
) -> tuple[int, ...]:
    product = _ref_multiply_polynomials(syndrome, locator)
    return tuple(
        product[index] if index < len(product) else 0
        for index in range(DQI_SYNDROME_COUNT)
    )


def _reference_roots(locator: tuple[int, ...]) -> tuple[int, ...]:
    alpha_inverse = _ref_inverse(_ALPHA)
    point = 1
    positions = []
    for position in range(FIELD_SIZE - 1):
        if _ref_evaluate(locator, point) == 0:
            positions.append(position)
        point = _ref_multiply(point, alpha_inverse)
    return tuple(positions)


def _reference_magnitudes(
    evaluator: tuple[int, ...],
    locator: tuple[int, ...],
    positions: tuple[int, ...],
) -> tuple[tuple[int, int], ...]:
    derivative = _ref_derivative(locator)
    result = []
    for position in positions:
        point = _ref_power(_ALPHA, -position)
        denominator = _ref_evaluate(derivative, point)
        if denominator == 0:
            raise AssertionError(f"zero derivative at position {position}")
        magnitude = _ref_multiply(
            _ref_evaluate(evaluator, point),
            _ref_inverse(denominator),
        )
        result.append((position, magnitude))
    return tuple(result)


def _pattern(
    weight: int,
    seed: int,
) -> tuple[tuple[int, int], ...]:
    rng = random.Random(seed)
    pattern_index = _PATTERN_SEEDS.index(seed)
    anchors = (
        (0, 1, 4094, 2047, 2048),
        (4094, 4093, 0, 2048, 2047),
    )[pattern_index]
    positions = list(anchors[:weight])
    while len(positions) < weight:
        candidate = rng.randrange(DQI_ERROR_SYMBOL_COUNT)
        if candidate not in positions:
            positions.append(candidate)

    errors = []
    for index, position in enumerate(positions):
        if pattern_index == 0:
            magnitudes = (1, 2, 0x800, 0xFFF, 0x53, 0xABC)
            magnitude = magnitudes[index % len(magnitudes)]
        else:
            magnitude = rng.randrange(1, FIELD_SIZE)
        errors.append((position, magnitude))
    return tuple(sorted(errors))


def _reference_eea(syndrome: tuple[int, ...]):
    r0 = (0,) * DQI_SYNDROME_COUNT + (1,)
    r1 = _trim(syndrome)
    s0, s1 = (1,), ()
    t0, t1 = (), (1,)
    active_steps = []
    while r1 and len(r1) - 1 >= _EEA_THRESHOLD:
        quotient, remainder = _ref_divide_polynomials(r0, r1)
        s2 = _ref_add_polynomials(
            s0,
            _ref_multiply_polynomials(quotient, s1),
        )
        t2 = _ref_add_polynomials(
            t0,
            _ref_multiply_polynomials(quotient, t1),
        )
        active_steps.append((quotient, remainder, s2, t2))
        r0, r1, s0, s1, t0, t1 = r1, remainder, s1, s2, t1, t2
    return active_steps, (r0, r1, s0, s1, t0, t1)


class ProductionFieldDifferentialTests(unittest.TestCase):
    def test_field_arithmetic_matches_independent_integer_polynomial_oracle(self):
        rng = random.Random(_FIELD_SAMPLE_SEED)
        values = {
            0,
            1,
            2,
            0x53,
            0x123,
            0x800,
            0xA53,
            0xFFF,
            *(rng.randrange(FIELD_SIZE) for _ in range(32)),
        }
        for left in sorted(values):
            self.assertEqual(validate_element(left), left)
            self.assertEqual(multiply(left, left), _ref_multiply(left, left))
            self.assertEqual(
                xor_accumulate_square(left, 0x321),
                (left, 0x321 ^ _ref_multiply(left, left)),
            )
            for exponent in (0, 1, 2, 12, FIELD_SIZE - 2):
                with self.subTest(power_base=left, exponent=exponent):
                    self.assertEqual(
                        power(left, exponent),
                        _ref_power(left, exponent),
                    )
            for right in sorted(values):
                with self.subTest(left=left, right=right):
                    self.assertEqual(add(left, right), left ^ right)
                    target = (left + right) & _FIELD_MASK
                    self.assertEqual(
                        xor_accumulate_add(left, right, target),
                        (left, right, target ^ (left ^ right)),
                    )
                    self.assertEqual(
                        multiply(left, right),
                        _ref_multiply(left, right),
                    )
                    target = (left ^ right) & _FIELD_MASK
                    self.assertEqual(
                        xor_accumulate_multiply(left, right, target),
                        (left, right, target ^ _ref_multiply(left, right)),
                    )
        for value in sorted(values - {0}):
            with self.subTest(inverse=value):
                expected_inverse = _ref_inverse(value)
                self.assertEqual(inverse(value), expected_inverse)
                self.assertEqual(_ref_multiply(value, expected_inverse), 1)
        self.assertEqual(xor_accumulate_inverse(0, 0xA53), (0, 0xA53))
        alpha_order = _ref_power(_ALPHA, FIELD_SIZE - 1)
        self.assertEqual(alpha_order, 1)
        for prime_factor in (3, 5, 7, 13):
            self.assertNotEqual(
                _ref_power(_ALPHA, (FIELD_SIZE - 1) // prime_factor),
                1,
            )

    def test_polynomial_operations_match_independent_differential_oracle(self):
        rng = random.Random(_POLYNOMIAL_SEED)
        cases = [
            ((), ()),
            ((0, 0), (1,)),
            ((1, 0, 0, 0x800), (0xFFF,)),
            ((0x123, 0xABC), (0x53, 0, 0x321, 0)),
        ]
        for _ in range(64):
            left = tuple(
                rng.randrange(FIELD_SIZE)
                for _ in range(rng.randrange(1, 10))
            )
            right = tuple(
                rng.randrange(FIELD_SIZE)
                for _ in range(rng.randrange(1, 10))
            )
            cases.append((left, right))

        for case_index, (left_input, right_input) in enumerate(cases):
            left = _trim(left_input)
            right = _trim(right_input)
            with self.subTest(case=case_index):
                self.assertEqual(
                    normalize(left_input),
                    left,
                )
                self.assertEqual(
                    add_polynomials(left_input, right_input),
                    _ref_add_polynomials(left, right),
                )
                self.assertEqual(
                    multiply_polynomials(left_input, right_input),
                    _ref_multiply_polynomials(left, right),
                )
                for point in (0, 1, 2, 0x800, 0xA53, 0xFFF):
                    self.assertEqual(
                        evaluate_polynomial(left_input, point),
                        _ref_evaluate(left, point),
                    )
                self.assertEqual(
                    formal_derivative(left_input),
                    _ref_derivative(left),
                )

                divisor = right if right else (1,)
                quotient, remainder = divide_polynomials(left_input, divisor)
                expected_quotient, expected_remainder = (
                    _ref_divide_polynomials(left, divisor)
                )
                self.assertEqual(quotient, expected_quotient)
                self.assertEqual(remainder, expected_remainder)

    def test_syndrome_construction_matches_direct_independent_summation(self):
        rng = random.Random(_FIELD_SAMPLE_SEED)
        sparse_errors = _pattern(35, _PATTERN_SEEDS[1])
        dense_errors = tuple(
            (position, rng.randrange(1, FIELD_SIZE))
            for position in rng.sample(range(DQI_ERROR_SYMBOL_COUNT), 128)
        )
        for label, errors in (
            ("zero", ()),
            ("sparse_weight_35", sparse_errors),
            ("deterministic_weight_128", dense_errors),
        ):
            error_vector = [0] * DQI_ERROR_SYMBOL_COUNT
            for position, magnitude in errors:
                error_vector[position] = magnitude
            snapshot = error_vector.copy()
            with self.subTest(vector=label):
                expected = _ref_syndrome(errors)
                self.assertEqual(compute_dqi_syndrome(error_vector), expected)
                self.assertEqual(error_vector, snapshot)

    def test_eea_final_state_and_active_trace_match_independent_polynomial_euclid(self):
        inputs = (
            _ref_syndrome(_pattern(1, _PATTERN_SEEDS[0])),
            _ref_syndrome(_pattern(17, _PATTERN_SEEDS[1])),
            _ref_syndrome(_pattern(35, _PATTERN_SEEDS[0])),
            (0,) * 35 + (1,) + (0,) * 34,
            tuple((index * 0x137 + 0x53) & _FIELD_MASK for index in range(70)),
        )
        for case_index, syndrome in enumerate(inputs):
            expected_steps, expected_final = _reference_eea(syndrome)
            actual = xor_accumulate_bounded_iterative_eea(syndrome)
            self.assertEqual(actual.active_rounds, len(expected_steps))
            actual_final = tuple(
                _trim(register)
                for register in actual.final_state.as_registers()
            )
            with self.subTest(case=case_index):
                self.assertEqual(actual_final, expected_final)
                active_trace = tuple(step for step in actual.trace if step.active)
                self.assertEqual(len(active_trace), len(expected_steps))
                for round_index, (trace, expected_step) in enumerate(
                    zip(active_trace, expected_steps),
                    start=1,
                ):
                    actual_step = tuple(
                        _trim(register)
                        for register in (
                            trace.quotient,
                            trace.remainder,
                            trace.s2,
                            trace.t2,
                        )
                    )
                    with self.subTest(round=round_index):
                        self.assertEqual(actual_step, expected_step)

    def test_supported_domain_end_to_end_differential_vectors(self):
        patterns = []
        for weight in (0, 1, 2, 3, 10, 17, 34, 35):
            if weight == 0:
                patterns.append((weight, None, ()))
            else:
                for seed in _PATTERN_SEEDS:
                    patterns.append((weight, seed, _pattern(weight, seed)))

        for case_index, (weight, seed, errors) in enumerate(patterns):
            syndrome = _ref_syndrome(errors)
            source = list(syndrome)
            source_snapshot = source.copy()
            with self.subTest(weight=weight, seed=seed, case=case_index):
                result = decode_syndrome(source)
                self.assertEqual(source, source_snapshot)
                self.assertEqual(result.syndrome, syndrome)
                if weight == 0:
                    self.assertEqual(result.status, "no_error")
                    self._assert_no_payload(result)
                    continue

                self.assertEqual(result.status, "decoded")
                locator = _reference_locator(errors)
                evaluator = _reference_evaluator(syndrome, locator)
                roots = _reference_roots(locator)
                magnitudes = _reference_magnitudes(evaluator, locator, roots)
                expected_vector = [0] * DQI_ERROR_SYMBOL_COUNT
                for position, magnitude in errors:
                    expected_vector[position] = magnitude

                self.assertEqual(result.locator_polynomial, locator)
                self.assertEqual(result.evaluator_polynomial, evaluator)
                self.assertEqual(result.error_positions, roots)
                self.assertEqual(result.position_magnitudes, magnitudes)
                self.assertEqual(result.error_symbols, tuple(expected_vector))
                self.assertEqual(roots, tuple(sorted(position for position, _ in errors)))
                self.assertEqual(magnitudes, tuple(sorted(errors)))
                self.assertEqual(_ref_syndrome(magnitudes), syndrome)

    def test_arbitrary_fixed_width_syndrome_outcomes_are_not_membership_claims(self):
        rng = random.Random(_ARBITRARY_SEED)
        dense = tuple(rng.randrange(FIELD_SIZE) for _ in range(DQI_SYNDROME_COUNT))
        cases = (
            ("all_zero", (0,) * DQI_SYNDROME_COUNT),
            ("sparse_constant", (1,) + (0,) * 69),
            ("single_degree_34", (0,) * 34 + (0x800,) + (0,) * 35),
            ("single_degree_35", (0,) * 35 + (1,) + (0,) * 34),
            ("single_degree_69", (0,) * 69 + (0xFFF,)),
            ("dense_fixed_seed", dense),
            (
                "alternating_repeated",
                tuple(0xA53 if index % 2 == 0 else 0x321 for index in range(70)),
            ),
        )
        observed = {}
        for label, syndrome in cases:
            with self.subTest(syndrome=label):
                result = decode_syndrome(syndrome)
                self.assertIsInstance(result, FullDecodeResult)
                observed[label] = result.status
                self.assertIn(
                    result.status,
                    ("no_error", "decoded", "decoding_failure", "verification_failure"),
                )
                if result.status == "decoded":
                    self.assertIsNotNone(result.error_symbols)
                    witness = tuple(
                        (position, value)
                        for position, value in enumerate(result.error_symbols)
                        if value
                    )
                    self.assertLessEqual(len(witness), 35)
                    self.assertEqual(_ref_syndrome(witness), syndrome)
                else:
                    self._assert_no_payload(result)
        self.assertEqual(observed["all_zero"], "no_error")
        self.assertEqual(observed["single_degree_35"], "decoding_failure")

    def _assert_no_payload(self, result: FullDecodeResult) -> None:
        self.assertIsNone(result.error_symbols)
        self.assertIsNone(result.error_positions)
        self.assertIsNone(result.position_magnitudes)
        self.assertIsNone(result.locator_polynomial)
        self.assertIsNone(result.evaluator_polynomial)


if __name__ == "__main__":
    unittest.main()
