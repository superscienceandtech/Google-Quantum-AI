"""Persistent P035 supplemental EEA trace checks.

The independent arithmetic and deterministic error-pattern helpers are
imported from P033's test module to avoid maintaining a second oracle.
Weights 2 and 34 are new EEA trace inputs; weights 1, 17, and 35 overlap
P033's trace cases and add state, transfer, and full-width replay checks.
"""

import unittest

from dqi_decoder.iterative_eea import (
    EEAState,
    EEA_MAX_ROUNDS,
    EEA_THRESHOLD,
    xor_accumulate_bounded_iterative_eea,
)
from dqi_decoder.reversible_eea import (
    MAX_EEA_R0_WIDTH,
    MAX_EEA_R1_WIDTH,
    MAX_EEA_S_COEFFICIENT_WIDTH,
    MAX_EEA_T_COEFFICIENT_WIDTH,
    xor_accumulate_capacity_aware_eea_transition,
)
from test_p033_production_field_validation import (
    _PATTERN_SEEDS,
    _pattern,
    _ref_add_polynomials,
    _ref_multiply_polynomials,
    _ref_syndrome,
    _reference_eea,
    _trim,
)

_WEIGHTS = (1, 2, 17, 34, 35)
_STATE_WIDTHS = (
    MAX_EEA_R0_WIDTH,
    MAX_EEA_R1_WIDTH,
    MAX_EEA_S_COEFFICIENT_WIDTH,
    MAX_EEA_S_COEFFICIENT_WIDTH,
    MAX_EEA_T_COEFFICIENT_WIDTH,
    MAX_EEA_T_COEFFICIENT_WIDTH,
)
_DIVIDEND = (0,) * (MAX_EEA_R0_WIDTH - 1) + (1,)


def _degree(polynomial: tuple[int, ...]) -> int:
    for index in range(len(polynomial) - 1, -1, -1):
        if polynomial[index]:
            return index
    return -1


def _pad(polynomial: tuple[int, ...], width: int) -> tuple[int, ...]:
    if len(polynomial) > width:
        raise AssertionError("independent polynomial exceeds register width")
    return polynomial + (0,) * (width - len(polynomial))


def _canonical_state(state: EEAState) -> tuple[tuple[int, ...], ...]:
    return tuple(_trim(register) for register in state.as_registers())


class SupplementalEEATraceTests(unittest.TestCase):
    def test_supported_domain_traces_match_independent_recurrence(self) -> None:
        cases = tuple(
            (weight, seed, _pattern(weight, seed))
            for weight in _WEIGHTS
            for seed in _PATTERN_SEEDS
        )
        self.assertEqual(len(cases), 10)
        active_round_total = 0

        for weight, seed, errors in cases:
            syndrome = _ref_syndrome(errors)
            expected_steps, expected_final = _reference_eea(syndrome)
            result = xor_accumulate_bounded_iterative_eea(syndrome)
            self.assertEqual(len(expected_steps), weight)
            self.assertEqual(result.active_rounds, weight)
            self.assertEqual(result.round_limit, EEA_MAX_ROUNDS)
            self.assertEqual(result.threshold, EEA_THRESHOLD)
            self.assertEqual(len(result.trace), EEA_MAX_ROUNDS)

            expected_initial = (
                _DIVIDEND,
                _pad(_trim(syndrome), MAX_EEA_R1_WIDTH),
                _pad((1,), MAX_EEA_S_COEFFICIENT_WIDTH),
                _pad((), MAX_EEA_S_COEFFICIENT_WIDTH),
                _pad((), MAX_EEA_T_COEFFICIENT_WIDTH),
                _pad((1,), MAX_EEA_T_COEFFICIENT_WIDTH),
            )
            canonical_initial = (
                _trim(_DIVIDEND),
                _trim(syndrome),
                (1,),
                (),
                (),
                (1,),
            )
            self.assertEqual(
                _canonical_state(result.initial_state),
                canonical_initial,
            )
            self.assertEqual(result.initial_state.as_registers(), expected_initial)
            self.assertEqual(result.input_syndrome, syndrome)
            self.assertEqual(
                tuple(map(len, result.initial_state.as_registers())),
                _STATE_WIDTHS,
            )

            reference_state = (
                _DIVIDEND,
                _trim(syndrome),
                (1,),
                (),
                (),
                (1,),
            )
            active_index = 0
            for slot, trace in enumerate(result.trace, start=1):
                with self.subTest(weight=weight, seed=hex(seed), slot=slot):
                    self.assertEqual(trace.round_index, slot)
                    self.assertEqual(
                        _canonical_state(trace.source_state),
                        reference_state,
                    )
                    self.assertEqual(
                        tuple(map(len, trace.source_state.as_registers())),
                        _STATE_WIDTHS,
                    )
                    self._assert_bezout_identity(reference_state, syndrome)
                    source_r0, source_r1, source_s0, source_s1, source_t0, source_t1 = (
                        reference_state
                    )
                    source_degree = _degree(source_r1)
                    should_be_active = (
                        source_degree >= EEA_THRESHOLD and source_degree >= 0
                    )
                    self.assertIs(trace.active, should_be_active)

                    if not should_be_active:
                        self.assertEqual(trace.next_state, trace.source_state)
                        self.assertIsNone(trace.quotient)
                        self.assertIsNone(trace.remainder)
                        self.assertIsNone(trace.s2)
                        self.assertIsNone(trace.t2)
                        continue

                    expected_q, expected_r, expected_s2, expected_t2 = (
                        expected_steps[active_index]
                    )
                    actual_outputs = (
                        trace.quotient,
                        trace.remainder,
                        trace.s2,
                        trace.t2,
                    )
                    expected_outputs = (
                        expected_q,
                        expected_r,
                        expected_s2,
                        expected_t2,
                    )
                    self.assertEqual(
                        tuple(_trim(value) for value in actual_outputs),
                        expected_outputs,
                    )

                    reconstructed_r0 = _ref_add_polynomials(
                        _ref_multiply_polynomials(expected_q, source_r1),
                        expected_r,
                    )
                    self.assertEqual(reconstructed_r0, source_r0)
                    self.assertLess(_degree(expected_r), source_degree)
                    self.assertEqual(
                        expected_s2,
                        _ref_add_polynomials(
                            source_s0,
                            _ref_multiply_polynomials(expected_q, source_s1),
                        ),
                    )
                    self.assertEqual(
                        expected_t2,
                        _ref_add_polynomials(
                            source_t0,
                            _ref_multiply_polynomials(expected_q, source_t1),
                        ),
                    )

                    reference_state = (
                        source_r1,
                        expected_r,
                        source_s1,
                        expected_s2,
                        source_t1,
                        expected_t2,
                    )
                    expected_next_state = tuple(
                        _pad(polynomial, width)
                        for polynomial, width in zip(
                            reference_state,
                            _STATE_WIDTHS,
                        )
                    )
                    self.assertEqual(
                        _canonical_state(trace.next_state),
                        reference_state,
                    )
                    self.assertEqual(
                        trace.next_state.as_registers(),
                        expected_next_state,
                    )
                    self.assertEqual(
                        tuple(map(len, trace.next_state.as_registers())),
                        _STATE_WIDTHS,
                    )
                    self._assert_bezout_identity(reference_state, syndrome)

                    self._assert_full_width_transition(
                        trace.source_state,
                        expected_outputs,
                    )
                    active_index += 1

            self.assertEqual(active_index, weight)
            active_round_total += active_index
            self.assertEqual(
                _canonical_state(result.final_state),
                expected_final,
            )
            self.assertEqual(result.final_state.as_registers(), tuple(
                _pad(polynomial, width)
                for polynomial, width in zip(expected_final, _STATE_WIDTHS)
            ))
            self.assertEqual(
                result.termination_reason,
                "below_threshold",
            )
            self.assertGreaterEqual(_degree(reference_state[1]), 0)
            self.assertLess(_degree(reference_state[1]), EEA_THRESHOLD)
        self.assertEqual(active_round_total, 178)

    def _assert_bezout_identity(
        self,
        state: tuple[tuple[int, ...], ...],
        syndrome: tuple[int, ...],
    ) -> None:
        r0, r1, s0, s1, t0, t1 = state
        for remainder, s_coefficient, t_coefficient in (
            (r0, s0, t0),
            (r1, s1, t1),
        ):
            reconstructed = _ref_add_polynomials(
                _ref_multiply_polynomials(s_coefficient, _DIVIDEND),
                _ref_multiply_polynomials(t_coefficient, _trim(syndrome)),
            )
            self.assertEqual(reconstructed, remainder)

    def _assert_full_width_transition(
        self,
        state: EEAState,
        expected_outputs: tuple[tuple[int, ...], ...],
    ) -> None:
        source = state.as_registers()
        quotient_width = len(state.r0)
        remainder_width = max(1, len(state.r1) - 1)
        s2_width = max(
            len(state.s0),
            len(state.r0) + len(state.s1) - 1,
        )
        t2_width = max(
            len(state.t0),
            len(state.r0) + len(state.t1) - 1,
        )
        output_widths = (
            quotient_width,
            remainder_width,
            s2_width,
            t2_width,
        )
        zero_targets = tuple((0,) * width for width in output_widths)
        computed = xor_accumulate_capacity_aware_eea_transition(
            *source,
            *zero_targets,
        )
        self.assertEqual(computed[:6], source)
        outputs = computed[6:]
        self.assertEqual(tuple(map(len, outputs)), output_widths)
        self.assertEqual(
            outputs,
            tuple(
                _pad(expected, width)
                for expected, width in zip(expected_outputs, output_widths)
            ),
        )
        self.assertFalse(any(outputs[2][MAX_EEA_S_COEFFICIENT_WIDTH:]))
        self.assertFalse(any(outputs[3][MAX_EEA_T_COEFFICIENT_WIDTH:]))

        replayed = xor_accumulate_capacity_aware_eea_transition(
            *source,
            *outputs,
        )
        self.assertEqual(replayed[:6], source)
        self.assertEqual(replayed[6:], zero_targets)


if __name__ == "__main__":
    unittest.main()
