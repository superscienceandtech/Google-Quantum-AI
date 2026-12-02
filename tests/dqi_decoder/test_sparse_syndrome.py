"""Differential tests for sparse DQI syndrome construction."""

import unittest

from dqi_decoder import compute_dqi_syndrome_sparse
from dqi_decoder.syndrome import (
    DQI_ERROR_SYMBOL_COUNT,
    DQI_SYNDROME_COUNT,
    compute_dqi_syndrome,
)
from test_p033_production_field_validation import _ref_syndrome


def _dense_input(
    entries: tuple[tuple[int, int], ...],
) -> list[int]:
    dense = [0] * DQI_ERROR_SYMBOL_COUNT
    for position, value in entries:
        dense[position] = value
    return dense


def _pattern(weight: int) -> tuple[tuple[int, int], ...]:
    if weight == DQI_ERROR_SYMBOL_COUNT:
        return tuple((position, position + 1) for position in range(weight))
    if weight == 0:
        return ()
    return tuple(
        ((index * 997) % DQI_ERROR_SYMBOL_COUNT, (index * 73 + 19) & 0xFFF or 1)
        for index in range(weight)
    )


class SparseSyndromeTests(unittest.TestCase):
    def assert_matches_dense_and_independent(
        self,
        entries: tuple[tuple[int, int], ...],
    ) -> tuple[int, ...]:
        dense = _dense_input(entries)
        expected = compute_dqi_syndrome(dense)
        actual = compute_dqi_syndrome_sparse(entries)
        independent = _ref_syndrome(entries)
        self.assertEqual(len(expected), DQI_SYNDROME_COUNT)
        self.assertEqual(actual, expected)
        self.assertEqual(actual, independent)
        return actual

    def test_empty_sparse_input_is_zero_vector(self) -> None:
        self.assertEqual(self.assert_matches_dense_and_independent(()), (0,) * 70)

    def test_position_zero_and_last_position(self) -> None:
        self.assert_matches_dense_and_independent(((0, 0xA53),))
        self.assert_matches_dense_and_independent(((4094, 0xB27),))

    def test_multiple_entries_and_zero_values(self) -> None:
        self.assert_matches_dense_and_independent(
            ((0, 0x123), (17, 0), (2048, 0xABC), (4094, 0x001))
        )

    def test_different_support_densities(self) -> None:
        for weight in (1, 2, 35, 256, 2048):
            with self.subTest(weight=weight):
                self.assert_matches_dense_and_independent(_pattern(weight))

    def test_maximum_support_of_unique_positions(self) -> None:
        entries = _pattern(DQI_ERROR_SYMBOL_COUNT)
        self.assertEqual(len(entries), DQI_ERROR_SYMBOL_COUNT)
        self.assertEqual(
            len({position for position, _ in entries}),
            DQI_ERROR_SYMBOL_COUNT,
        )
        self.assert_matches_dense_and_independent(entries)

    def test_repeated_calls_and_input_order_are_deterministic(self) -> None:
        entries = [[0, 0x111], [23, 0x222], [4094, 0x333]]
        reversed_entries = list(reversed(entries))
        original = [entry.copy() for entry in entries]

        expected = compute_dqi_syndrome_sparse(entries)
        self.assertEqual(compute_dqi_syndrome_sparse(entries), expected)
        self.assertEqual(compute_dqi_syndrome_sparse(reversed_entries), expected)
        self.assertEqual(entries, original)

    def test_invalid_positions_are_rejected(self) -> None:
        for entries, error_type in (
            (((-1, 1),), ValueError),
            (((4095, 1),), ValueError),
            ((("1", 1),), TypeError),
            (((True, 1),), TypeError),
        ):
            with self.subTest(entries=entries):
                with self.assertRaises(error_type):
                    compute_dqi_syndrome_sparse(entries)

    def test_invalid_field_elements_are_rejected(self) -> None:
        for entries, error_type in (
            (((1, -1),), ValueError),
            (((1, 4096),), ValueError),
            (((1, True),), TypeError),
        ):
            with self.subTest(entries=entries):
                with self.assertRaises(error_type):
                    compute_dqi_syndrome_sparse(entries)

    def test_duplicate_positions_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "duplicate sparse position"):
            compute_dqi_syndrome_sparse(((7, 1), (7, 2)))

    def test_malformed_entries_and_outer_input_are_rejected(self) -> None:
        for entries in (((),), ((1,),), ((1, 2, 3),), (("1", 2),)):
            with self.subTest(entries=entries):
                with self.assertRaises(TypeError):
                    compute_dqi_syndrome_sparse(entries)

        for entries in ("1,2", b"1,2", None):
            with self.subTest(entries=entries):
                with self.assertRaises(TypeError):
                    compute_dqi_syndrome_sparse(entries)


if __name__ == "__main__":
    unittest.main()
