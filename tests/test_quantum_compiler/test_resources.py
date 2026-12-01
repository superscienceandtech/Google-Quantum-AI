import unittest

from quantum_compiler.model import Circuit, Instruction, Wire, WireKind
from quantum_compiler.resources import measure_resources


class StructuralResourceTests(unittest.TestCase):
    def test_metrics_are_read_from_the_actual_typed_circuit(self) -> None:
        x = Instruction("X", (Wire(WireKind.QUBIT, 0),))
        z = Instruction(
            "Z_POW",
            (Wire(WireKind.QUBIT, 1),),
            exponent="0.25",
        )
        resources = measure_resources(Circuit((x, z)))
        self.assertEqual(resources.qubit_count, 2)
        self.assertEqual(resources.bit_count, 0)
        self.assertEqual(resources.instruction_count, 2)
        self.assertEqual(resources.opcode_counts, {"X": 1, "Z_POW": 1})
        self.assertEqual(resources.z_pow_count, 1)
        self.assertNotIn("score", resources.to_dict())

    def test_resource_report_rejects_non_circuit_input(self) -> None:
        with self.assertRaises(TypeError):
            measure_resources(object())


if __name__ == "__main__":
    unittest.main()
