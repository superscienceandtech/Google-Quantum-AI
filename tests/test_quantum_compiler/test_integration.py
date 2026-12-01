import unittest

from quantum_compiler import (
    measure_resources,
    parse_kmx,
    serialize_kmx,
)
from quantum_compiler.passes import cancel_adjacent_involutions


class QuantumCompilerIntegrationTests(unittest.TestCase):
    def test_parse_optimize_serialize_and_measure(self) -> None:
        text = (
            'REGISTER r0 "work"\n'
            "APPEND_TO_REGISTER q0 r0\n"
            "X q0\n"
            "X q0\n"
            "Z_POW q0 0.25\n"
        )
        circuit = parse_kmx(text)
        optimized = cancel_adjacent_involutions(circuit)
        rendered = serialize_kmx(optimized.circuit)
        reparsed = parse_kmx(rendered)
        resources = measure_resources(reparsed)

        self.assertIn('REGISTER r0 "work"', rendered)
        self.assertIn("Z_POW q0 0.25", rendered)
        self.assertEqual(resources.instruction_count, 3)
        self.assertEqual(resources.opcode_counts["Z_POW"], 1)
        self.assertEqual(resources.z_pow_count, 1)
        self.assertEqual(optimized.canceled_pairs, 1)


if __name__ == "__main__":
    unittest.main()
