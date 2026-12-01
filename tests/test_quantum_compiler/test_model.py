import unittest

from quantum_compiler.model import (
    Circuit,
    Instruction,
    QuantumCompilerError,
    Wire,
    WireKind,
)


class TypedIrModelTests(unittest.TestCase):
    def test_wire_rejects_negative_or_non_integer_indices(self) -> None:
        with self.assertRaises(QuantumCompilerError):
            Wire(WireKind.QUBIT, -1)
        with self.assertRaises(QuantumCompilerError):
            Wire(WireKind.QUBIT, 1.5)

    def test_circuit_requires_an_immutable_instruction_tuple(self) -> None:
        x = Instruction("X", (Wire(WireKind.QUBIT, 0),))
        circuit = Circuit((x,))
        self.assertIsInstance(circuit.instructions, tuple)

    def test_z_pow_requires_decimal_exponent_and_qubit_operand(self) -> None:
        with self.assertRaises(QuantumCompilerError):
            Instruction(
                "Z_POW",
                (Wire(WireKind.QUBIT, 0),),
                exponent="1e-2",
            )
        with self.assertRaises(QuantumCompilerError):
            Instruction(
                "Z_POW",
                (Wire(WireKind.BIT, 0),),
                exponent="0.25",
            )

    def test_circuit_rejects_duplicate_or_conflicting_register_metadata(
        self,
    ) -> None:
        first = Instruction(
            "REGISTER",
            (Wire(WireKind.REGISTER, 0),),
            text="one",
        )
        repeat = Instruction(
            "REGISTER",
            (Wire(WireKind.REGISTER, 0),),
            text="one",
        )
        with self.assertRaises(QuantumCompilerError):
            Circuit((first, repeat))

        conflict = Instruction(
            "REGISTER",
            (Wire(WireKind.REGISTER, 1),),
            text="one",
        )
        with self.assertRaises(QuantumCompilerError):
            Circuit((first, conflict))


if __name__ == "__main__":
    unittest.main()
