import unittest

from quantum_compiler.model import Circuit, Instruction, Wire, WireKind
from quantum_compiler.passes import cancel_adjacent_involutions


class AdjacentInvolutionPassTests(unittest.TestCase):
    def test_identical_adjacent_x_pair_is_removed(self) -> None:
        x = Instruction("X", (Wire(WireKind.QUBIT, 0),))
        result = cancel_adjacent_involutions(Circuit((x, x)))
        self.assertEqual(result.circuit.instructions, ())
        self.assertEqual(result.canceled_pairs, 1)

    def test_metadata_and_measurement_boundaries_are_not_crossed(self) -> None:
        x = Instruction("X", (Wire(WireKind.QUBIT, 0),))
        measure = Instruction(
            "HMR",
            (Wire(WireKind.QUBIT, 0), Wire(WireKind.BIT, 0)),
        )
        result = cancel_adjacent_involutions(Circuit((x, measure, x)))
        self.assertEqual(result.circuit.instructions, (x, measure, x))
        self.assertEqual(result.canceled_pairs, 0)

    def test_condition_changes_and_self_conditioned_bit_invert_are_preserved(
        self,
    ) -> None:
        push = Instruction("PUSH_CONDITION", (), condition=0)
        pop = Instruction("POP_CONDITION")
        bit_invert = Instruction(
            "BIT_INVERT",
            (Wire(WireKind.BIT, 0),),
        )
        result = cancel_adjacent_involutions(
            Circuit((push, bit_invert, pop, bit_invert))
        )
        self.assertEqual(
            result.circuit.instructions,
            (push, bit_invert, pop, bit_invert),
        )
        self.assertEqual(result.canceled_pairs, 0)

    def test_pass_result_records_before_after_resources_and_provenance(
        self,
    ) -> None:
        x = Instruction("X", (Wire(WireKind.QUBIT, 0),))
        result = cancel_adjacent_involutions(Circuit((x, x)))
        self.assertEqual(result.pass_name, "cancel_adjacent_involutions")
        self.assertEqual(result.before.instruction_count, 2)
        self.assertEqual(result.after.instruction_count, 0)


if __name__ == "__main__":
    unittest.main()
