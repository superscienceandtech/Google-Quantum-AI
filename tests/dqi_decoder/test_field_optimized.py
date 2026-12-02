"""Correctness tests for the opt-in GF(2^12) log-table candidate."""

import random
import unittest

from dqi_decoder import field
from dqi_decoder import field_optimized as candidate


def _reference_multiply(left: int, right: int) -> int:
    product = 0
    while right:
        if right & 1:
            product ^= left
        left <<= 1
        right >>= 1
    while product.bit_length() > field.FIELD_DEGREE:
        product ^= field.FIELD_MODULUS_POLYNOMIAL << (
            product.bit_length() - field.FIELD_DEGREE - 1
        )
    return product & (field.FIELD_SIZE - 1)


class OptimizedFieldTests(unittest.TestCase):
    def test_square_all_elements(self):
        for value in range(field.FIELD_SIZE):
            with self.subTest(value=value):
                self.assertEqual(candidate.square(value), field.multiply(value, value))

    def test_inverse_all_nonzero_elements(self):
        for value in range(1, field.FIELD_SIZE):
            with self.subTest(value=value):
                actual = candidate.inverse(value)
                self.assertEqual(actual, field.inverse(value))
                self.assertEqual(_reference_multiply(value, actual), 1)

    def test_zero_and_invalid_boundaries(self):
        with self.assertRaisesRegex(ValueError, "zero"):
            candidate.inverse(0)
        for value in (-1, field.FIELD_SIZE):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    candidate.square(value)
                with self.assertRaises(ValueError):
                    candidate.inverse(value)
                with self.assertRaises(ValueError):
                    candidate.multiply(value, 1)
        for value in (True, 1.0, "1"):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    candidate.square(value)

    def test_exhaustive_multiplication(self):
        for left in range(field.FIELD_SIZE):
            for right in range(field.FIELD_SIZE):
                actual = candidate.multiply(left, right)
                expected = _reference_multiply(left, right)
                if actual != expected:
                    self.fail(
                        f"multiplication mismatch at ({left:#x}, {right:#x}): "
                        f"{actual:#x} != {expected:#x}"
                    )

    def test_multiplication_field_properties_and_random_cases(self):
        rng = random.Random(0x5048)
        for _ in range(4096):
            left = rng.randrange(field.FIELD_SIZE)
            right = rng.randrange(field.FIELD_SIZE)
            self.assertEqual(
                candidate.multiply(left, right),
                field.multiply(left, right),
            )
            self.assertEqual(
                candidate.multiply(left, right),
                candidate.multiply(right, left),
            )
        for value in range(field.FIELD_SIZE):
            self.assertEqual(candidate.multiply(value, 0), 0)
            self.assertEqual(candidate.multiply(value, 1), value)

    def test_power_matches_baseline(self):
        rng = random.Random(0x5048)
        for _ in range(4096):
            base = rng.randrange(field.FIELD_SIZE)
            exponent = rng.randrange(0, 8192)
            self.assertEqual(candidate.power(base, exponent), field.power(base, exponent))
        with self.assertRaises(ValueError):
            candidate.power(2, -1)
        with self.assertRaises(TypeError):
            candidate.power(2, True)


if __name__ == "__main__":
    unittest.main()
