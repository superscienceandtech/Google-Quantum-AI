import unittest

from quantum_compiler.kmx import KmxAdapterError, parse_kmx, serialize_kmx


class KmxAdapterTests(unittest.TestCase):
    def test_supported_text_round_trips_canonically(self) -> None:
        text = (
            'REGISTER r0 "work"\n'
            "APPEND_TO_REGISTER q0 r0\n"
            "X q0\n"
            "Z_POW q0 0.25\n"
        )
        circuit = parse_kmx(text)
        rendered = serialize_kmx(circuit)
        reparsed = parse_kmx(rendered)
        self.assertEqual(reparsed, circuit)

    def test_malformed_z_pow_and_quoted_text_are_rejected(self) -> None:
        with self.assertRaises(KmxAdapterError):
            parse_kmx("Z_POW q0 1e-2")
        with self.assertRaises(KmxAdapterError):
            parse_kmx('INFO_TAG "unterminated')

    def test_register_metadata_is_preserved(self) -> None:
        circuit = parse_kmx(
            'REGISTER r0 "named"\nAPPEND_TO_REGISTER q3 r0\n'
        )
        rendered = serialize_kmx(circuit)
        reparsed = parse_kmx(rendered)
        self.assertEqual(reparsed, circuit)


if __name__ == "__main__":
    unittest.main()
