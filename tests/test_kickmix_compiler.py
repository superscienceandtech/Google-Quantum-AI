import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.kickmix_compiler import (
    MAX_COMPETITION_QUBIT_OR_BIT_ID,
    MAX_UPSTREAM_QUBIT_OR_BIT_ID,
    Circuit,
    KmxSyntaxError,
    Wire,
    WireKind,
    _open_windows_kmx_path,
    _read_kmx_path,
    _write_exclusive,
    compile_kmx,
    main,
    parse_kmx,
    serialize_kmx,
    summarize_resources,
)
from tools.participant_optimizer import cancel_adjacent_involutions


def simulate_reversible_phase(circuit, qubit_state, bit_state):
    qubits = list(qubit_state)
    bits = list(bit_state)
    phase = 0
    condition_stack = []

    for instruction in circuit.instructions:
        opcode = instruction.opcode
        if opcode == "PUSH_CONDITION":
            condition_stack.append(bool(bits[instruction.condition]))
            continue
        if opcode == "POP_CONDITION":
            if condition_stack:
                condition_stack.pop()
            continue
        if opcode in {"REGISTER", "APPEND_TO_REGISTER", "INFO_TAG", "DEBUG_PRINT"}:
            continue
        if not all(condition_stack):
            continue
        if instruction.condition is not None and not bits[instruction.condition]:
            continue
        qubits_used = [wire.index for wire in instruction.operands if wire.kind is WireKind.QUBIT]
        if opcode == "X":
            qubits[qubits_used[0]] ^= 1
        elif opcode == "CX":
            control, target = qubits_used
            qubits[target] ^= qubits[control]
        elif opcode == "CCX":
            control_a, control_b, target = qubits_used
            qubits[target] ^= qubits[control_a] & qubits[control_b]
        elif opcode == "Z":
            phase ^= qubits[qubits_used[0]]
        elif opcode == "CZ":
            phase ^= qubits[qubits_used[0]] & qubits[qubits_used[1]]
        elif opcode == "CCZ":
            phase ^= qubits[qubits_used[0]] & qubits[qubits_used[1]] & qubits[qubits_used[2]]
        elif opcode == "NEG":
            phase ^= 1
        elif opcode == "SWAP":
            left, right = qubits_used
            qubits[left], qubits[right] = qubits[right], qubits[left]
        elif opcode == "CSWAP":
            control, left, right = qubits_used
            if qubits[control]:
                qubits[left], qubits[right] = qubits[right], qubits[left]
        elif opcode == "BIT_INVERT":
            target = instruction.operands[0].index
            bits[target] ^= 1
        elif opcode == "BIT_STORE0":
            bits[instruction.operands[0].index] = 0
        elif opcode == "BIT_STORE1":
            bits[instruction.operands[0].index] = 1
    return tuple(qubits), tuple(bits), phase


class KickmixCompilerTests(unittest.TestCase):
    def test_round_trip_all_supported_instruction_families(self):
        source = (
            '# Unicode in comments is permitted: \u03bb\n'
            'REGISTER r0 "state\\Pmain"\n'
            "APPEND_TO_REGISTER q0 r0\n"
            'REGISTER r1 "classical"\n'
            "APPEND_TO_REGISTER b0 r1\n"
            "X q0 if b0\n"
            "CX q0 q1\n"
            "CCX q0 q1 q2\n"
            "Z q2\n"
            "CZ q0 q1\n"
            "CCZ q0 q1 q2\n"
            "Z_POW q2 0.500000000000000000000000000000000000005\n"
            "NEG if b0\n"
            "SWAP q0 q1\n"
            "CSWAP q0 q1 q2\n"
            "R q0\n"
            "HMR q0 b1 if b0\n"
            "BIT_INVERT b0\n"
            "BIT_STORE0 b1 if b0\n"
            "BIT_STORE1 b1\n"
            "PUSH_CONDITION if b0\n"
            "POP_CONDITION\n"
            'INFO_TAG "tag\\Qquoted\\Bslash\\Pmark\\nline"\n'
            "DEBUG_PRINT q0 b0 r0 if b1\n"
            "DEBUG_PRINT\n"
        )

        circuit = parse_kmx(source)
        canonical = serialize_kmx(circuit)
        self.assertEqual(parse_kmx(canonical), circuit)
        self.assertIn('REGISTER r0 "state\\Pmain"\n', canonical)
        self.assertIn(
            'INFO_TAG "tag\\Qquoted\\Bslash\\Pmark\\nline"\n', canonical
        )
        self.assertIn(
            "Z_POW q2 0.500000000000000000000000000000000000005\n", canonical
        )
        self.assertNotIn("\u03bb", canonical)

    def test_comments_and_line_endings_are_nonsemantic(self):
        circuit = parse_kmx("X q0 # first\r\n\n\tZ q1\r")
        self.assertEqual(
            serialize_kmx(circuit),
            "X q0\nZ q1\n",
        )

    def test_rejects_bad_syntax_and_unsupported_instructions_with_line(self):
        for source in (
            "UNKNOWN q0\n",
            "CX q0\n",
            "HMR q0 q1\n",
            "Z_POW q0 1e-3\n",
            'INFO_TAG "a#b"\n',
            'INFO_TAG "bad\\xescape"\n',
            "X q0 if q1\n",
            "PUSH_CONDITION b0\n",
            "POP_CONDITION if b0\n",
        ):
            with self.subTest(source=source), self.assertRaises(KmxSyntaxError):
                parse_kmx(source)

        with self.assertRaisesRegex(KmxSyntaxError, "line 2"):
            parse_kmx("# comment\nCX q0\n")

    def test_registers_support_sparse_ids_unnamed_entries_and_upstream_overwrite(self):
        source = (
            "APPEND_TO_REGISTER q0 r2\n"
            "REGISTER r2\n"
            'REGISTER r2 "state"\n'
            'REGISTER r4 "other"\n'
        )
        circuit = parse_kmx(source)
        self.assertEqual(serialize_kmx(circuit), source)
        self.assertEqual(summarize_resources(circuit).register_count, 5)
        with self.assertRaisesRegex(KmxSyntaxError, "every register"):
            compile_kmx(source)

    def test_register_names_must_be_unique_when_nonempty(self):
        with self.assertRaisesRegex(KmxSyntaxError, "duplicate register name"):
            parse_kmx('REGISTER r0 "state"\nREGISTER r1 "state"\n')

    def test_metric_profile_uses_final_name_for_redeclared_register(self):
        source = 'REGISTER r0 "before"\nREGISTER r0 "after"\nX q0\n'
        self.assertEqual(compile_kmx(source, optimize=False).output_text, source)
        self.assertEqual(
            Wire(WireKind.QUBIT, MAX_COMPETITION_QUBIT_OR_BIT_ID).index,
            MAX_COMPETITION_QUBIT_OR_BIT_ID,
        )
        self.assertEqual(
            parse_kmx(f"X q{MAX_COMPETITION_QUBIT_OR_BIT_ID}\n").instructions[0].operands[0].index,
            MAX_COMPETITION_QUBIT_OR_BIT_ID,
        )
        with self.assertRaises(KmxSyntaxError):
            compile_kmx(f"X q{MAX_COMPETITION_QUBIT_OR_BIT_ID}\n")
        with self.assertRaises(KmxSyntaxError):
            compile_kmx(f"X q0 if b{MAX_COMPETITION_QUBIT_OR_BIT_ID}\n")
        with self.assertRaises(ValueError):
            Wire(WireKind.QUBIT, MAX_UPSTREAM_QUBIT_OR_BIT_ID)

    def test_wire_ids_reject_large_significant_values_before_integer_conversion(self):
        source = f"X q{'9' * 5000}\n"
        with patch("builtins.int", side_effect=AssertionError("large integer conversion")):
            with self.assertRaises(KmxSyntaxError):
                parse_kmx(source)

    def test_wire_ids_preserve_leading_zeroes(self):
        circuit = parse_kmx(f"X q{'0' * 5000}1\n")
        self.assertEqual(circuit.instructions[0].operands[0].index, 1)

    def test_z_pow_exponent_rejects_excessive_text_before_decimal_parsing(self):
        source = f"Z_POW q0 {'9' * 5000}.0\n"
        with patch(
            "tools.kickmix_compiler.Decimal",
            side_effect=AssertionError("excessive exponent was decoded"),
        ):
            with self.assertRaises(KmxSyntaxError):
                parse_kmx(source)

    def test_resource_summary_counts_typed_ids_and_metadata(self):
        circuit = parse_kmx(
            'REGISTER r0 "state"\n'
            "APPEND_TO_REGISTER q3 r0\n"
            "X q7 if b4\n"
            "DEBUG_PRINT r0\n"
        )

        summary = summarize_resources(circuit)
        self.assertEqual(summary.qubit_count, 8)
        self.assertEqual(summary.bit_count, 5)
        self.assertEqual(summary.register_count, 1)
        self.assertEqual(summary.instruction_count, 4)
        self.assertEqual(dict(summary.opcode_counts)["X"], 1)
        self.assertEqual(summarize_resources(parse_kmx("DEBUG_PRINT r7\n")).register_count, 0)

    def test_optimizer_preserves_semantics_exhaustively_on_supported_subset(self):
        source = (
            "X q0\nX q0\n"
            "CX q0 q1 if b0\nCX q0 q1 if b0\n"
            "CCX q0 q1 q2\nCCX q0 q1 q2\n"
            "Z q2\nZ q2\n"
            "CZ q0 q2 if b1\nCZ q0 q2 if b1\n"
            "CCZ q0 q1 q2\nCCZ q0 q1 q2\n"
            "SWAP q0 q1\nSWAP q0 q1\n"
            "CSWAP q0 q1 q2 if b1\nCSWAP q0 q1 q2 if b1\n"
            "NEG if b0\nNEG if b0\n"
            "BIT_INVERT b1 if b0\nBIT_INVERT b1 if b0\n"
            "BIT_INVERT b0 if b0\nBIT_INVERT b0 if b0\n"
        )
        original = parse_kmx(source)
        result = cancel_adjacent_involutions(original)

        self.assertEqual(result.canceled_pairs, 10)
        self.assertEqual(len(result.circuit.instructions), 2)
        for qubit_value in range(8):
            qubits = tuple((qubit_value >> bit) & 1 for bit in range(3))
            for classical_value in range(4):
                bits = tuple((classical_value >> bit) & 1 for bit in range(2))
                self.assertEqual(
                    simulate_reversible_phase(original, qubits, bits),
                    simulate_reversible_phase(result.circuit, qubits, bits),
                )

    def test_optimizer_does_not_cancel_self_conditioned_bit_invert(self):
        circuit = parse_kmx("BIT_INVERT b0 if b0\nBIT_INVERT b0 if b0\n")
        result = cancel_adjacent_involutions(circuit)
        self.assertEqual(result.canceled_pairs, 0)
        self.assertEqual(len(result.circuit.instructions), 2)
        self.assertNotEqual(
            simulate_reversible_phase(circuit, (), (1,)),
            simulate_reversible_phase(Circuit(()), (), (1,)),
        )

    def test_optimizer_does_not_cancel_across_metadata(self):
        circuit = parse_kmx(
            'REGISTER r0 "state"\n'
            "X q0\n"
            'INFO_TAG "boundary"\n'
            "X q0\n"
            'INFO_TAG "condition-boundary"\n'
            "X q0\n"
            "PUSH_CONDITION if b0\n"
            "POP_CONDITION\n"
            "X q0\n"
        )
        result = cancel_adjacent_involutions(circuit)
        self.assertEqual(result.canceled_pairs, 0)
        self.assertEqual(len(result.circuit.instructions), len(circuit.instructions))

    def test_parser_rejects_repeated_multi_qubit_operands(self):
        for source in ("CX q1 q1\n", "CCX q0 q1 q0\n", "CSWAP q0 q1 q1\n"):
            with self.subTest(source=source), self.assertRaisesRegex(
                KmxSyntaxError, "cannot repeat a qubit operand"
            ):
                parse_kmx(source)

    def test_optimizer_respects_condition_stack_snapshot_semantics(self):
        circuit = parse_kmx(
            "PUSH_CONDITION if b0\n"
            "BIT_STORE0 b0\n"
            "X q0\n"
            "POP_CONDITION\n"
            "POP_CONDITION\n"
        )
        for initial_bit in (0, 1):
            self.assertEqual(
                simulate_reversible_phase(circuit, (0,), (initial_bit,)),
                ((initial_bit,), (0,), 0),
            )

        nested = parse_kmx(
            "PUSH_CONDITION if b0\n"
            "PUSH_CONDITION if b1\n"
            "X q0 if b2\n"
            "POP_CONDITION\n"
            "POP_CONDITION\n"
        )
        optimized_nested = cancel_adjacent_involutions(nested)
        self.assertEqual(optimized_nested.canceled_pairs, 0)
        for classical_value in range(8):
            bits = tuple((classical_value >> bit) & 1 for bit in range(3))
            for initial_qubit in (0, 1):
                expected = initial_qubit ^ (bits[0] & bits[1] & bits[2])
                self.assertEqual(
                    simulate_reversible_phase(nested, (initial_qubit,), bits),
                    simulate_reversible_phase(
                        optimized_nested.circuit, (initial_qubit,), bits
                    ),
                )
                self.assertEqual(
                    simulate_reversible_phase(nested, (initial_qubit,), bits)[0],
                    (expected,),
                )

        cancelable = parse_kmx(
            "PUSH_CONDITION if b0\n"
            "X q0\n"
            "X q0\n"
            "POP_CONDITION\n"
        )
        optimized = cancel_adjacent_involutions(cancelable)
        self.assertEqual(optimized.canceled_pairs, 1)
        for initial_bit in (0, 1):
            for initial_qubit in (0, 1):
                self.assertEqual(
                    simulate_reversible_phase(cancelable, (initial_qubit,), (initial_bit,)),
                    simulate_reversible_phase(
                        optimized.circuit, (initial_qubit,), (initial_bit,)
                    ),
                )

    def test_optimizer_never_cancels_reset_or_measurement_boundaries(self):
        circuit = parse_kmx(
            "R q0\n"
            "R q0\n"
            "HMR q0 b0\n"
            "HMR q0 b0\n"
        )
        result = cancel_adjacent_involutions(circuit)
        self.assertEqual(result.canceled_pairs, 0)
        self.assertEqual(result.circuit, circuit)

    def test_compile_is_deterministic_and_reports_provenance(self):
        source = 'REGISTER r0 "state"\nAPPEND_TO_REGISTER q0 r0\nX q0\nX q0\n'
        first = compile_kmx(source)
        second = compile_kmx(source)
        self.assertEqual(first, second)
        self.assertEqual(first.canceled_pairs, 1)
        self.assertEqual(first.after.instruction_count, 2)
        self.assertEqual(
            first.output_sha256,
            __import__("hashlib").sha256(first.output_text.encode("ascii")).hexdigest(),
        )
        self.assertEqual(
            compile_kmx(source, optimize=False).output_text,
            source,
        )

    def test_compile_kmx_rejects_non_text_with_type_error(self):
        with self.assertRaises(TypeError):
            compile_kmx(None)

    def test_cli_writes_exclusively_and_emits_machine_readable_provenance(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "input.kmx"
            output = root / "output.kmx"
            source.write_text("X q0\nX q0\n", encoding="ascii")

            stdout = io.StringIO()
            stderr = io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                status = main([str(source), str(output)])
            self.assertEqual(status, 0, stderr.getvalue())
            self.assertEqual(stderr.getvalue(), "")
            self.assertEqual(output.read_text(encoding="ascii"), "")
            self.assertEqual(json.loads(stdout.getvalue())["canceled_pairs"], 1)

            output.write_text("preserve", encoding="ascii")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(stderr):
                status = main([str(source), str(output)])
            self.assertEqual(status, 3, stderr.getvalue())
            self.assertEqual(output.read_text(encoding="ascii"), "preserve")

    def test_module_cli_compiles_with_the_canonical_circuit_type(self):
        source_text = 'REGISTER r0 "state"\nX q0\n'
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "input.kmx"
            output = root / "output.kmx"
            source.write_text(source_text, encoding="utf-8")
            completed = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "tools.kickmix_compiler",
                    str(source),
                    str(output),
                ],
                cwd=Path(__file__).resolve().parents[1],
                capture_output=True,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                text=True,
                timeout=10,
                check=False,
            )
            self.assertEqual(
                completed.returncode,
                0,
                f"stdout={completed.stdout!r} stderr={completed.stderr!r}",
            )
            record = json.loads(completed.stdout)
            self.assertEqual(output.read_text(encoding="utf-8"), source_text)
            self.assertEqual(record["canceled_pairs"], 0)

    @unittest.skipUnless(hasattr(os, "O_NOFOLLOW"), "no-follow file open is required")
    def test_cli_rejects_symlink_input(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "input.kmx"
            link = root / "link.kmx"
            output = root / "output.kmx"
            source.write_text("X q0\n", encoding="ascii")
            link.symlink_to(source)

            with contextlib.redirect_stderr(io.StringIO()):
                status = main([str(link), str(output)])
            self.assertEqual(status, 2)
            self.assertFalse(output.exists())

    @unittest.skipUnless(
        os.name == "posix"
        and hasattr(os, "O_NOFOLLOW")
        and os.open in os.supports_dir_fd
        and os.symlink in os.supports_dir_fd,
        "descriptor-relative no-follow opens are required",
    )
    def test_input_open_does_not_follow_symlink_substituted_at_open(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "input.kmx"
            outside = root / "outside.kmx"
            source.write_text("X q0\n", encoding="ascii")
            outside.write_text("Z q0\n", encoding="ascii")
            real_open = os.open
            dir_fd_functions = os.supports_dir_fd
            replaced = False

            def replace_before_open(path, flags, *args, **kwargs):
                nonlocal replaced
                if path == source.name and kwargs.get("dir_fd") is not None:
                    replaced = True
                    os.unlink(path, dir_fd=kwargs["dir_fd"])
                    os.symlink(outside, path, dir_fd=kwargs["dir_fd"])
                return real_open(path, flags, *args, **kwargs)

            with patch(
                "tools.kickmix_compiler.os.open",
                side_effect=replace_before_open,
            ) as patched_open:
                with patch(
                    "tools.kickmix_compiler.os.supports_dir_fd",
                    dir_fd_functions | {patched_open},
                ):
                    with self.assertRaises(OSError):
                        _read_kmx_path(source)

            self.assertTrue(replaced)

    @unittest.skipUnless(os.name == "posix", "POSIX symlink behavior required")
    def test_input_rejects_symlinked_parent_directory(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            real_directory = root / "real"
            real_directory.mkdir()
            source = real_directory / "input.kmx"
            source.write_text("X q0\n", encoding="ascii")
            alias = root / "alias"
            alias.symlink_to(real_directory, target_is_directory=True)

            with self.assertRaises(OSError):
                _read_kmx_path(alias / source.name)

    @unittest.skipUnless(os.name == "posix", "POSIX capability fallback required")
    def test_input_fails_closed_without_descriptor_relative_open(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            source = Path(temporary_directory) / "input.kmx"
            source.write_text("X q0\n", encoding="ascii")

            with patch("tools.kickmix_compiler.os.supports_dir_fd", frozenset()):
                with self.assertRaisesRegex(
                    OSError,
                    "descriptor-relative no-follow path traversal is unavailable",
                ):
                    _read_kmx_path(source)

    def test_windows_parent_inspection_fails_closed_on_attribute_error(self):
        import ctypes
        from tools.kickmix_compiler import _reject_windows_reparse_components

        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "input.kmx"
            get_attributes = unittest.mock.Mock(return_value=0xFFFFFFFF)
            fake_kernel32 = unittest.mock.Mock()
            fake_kernel32.GetFileAttributesW = get_attributes
            win_error = unittest.mock.Mock(side_effect=lambda code: OSError(code, "access denied"))

            fake_os = SimpleNamespace(name="nt", path=os.path)
            with patch("tools.kickmix_compiler.os", fake_os):
                with patch.object(
                    ctypes,
                    "WinDLL",
                    return_value=fake_kernel32,
                    create=True,
                ) as load_library:
                    with patch.object(
                        ctypes,
                        "get_last_error",
                        return_value=5,
                        create=True,
                    ):
                        with patch.object(
                            ctypes,
                            "WinError",
                            win_error,
                            create=True,
                        ):
                            with self.assertRaises(OSError) as raised:
                                _reject_windows_reparse_components(path)

            self.assertEqual(raised.exception.errno, 5)
            self.assertEqual(win_error.call_args.args, (5,))
            load_library.assert_called_once_with("kernel32", use_last_error=True)

    def test_windows_handle_conversion_failure_closes_native_handle(self):
        import ctypes

        native_handle = 123
        kernel32 = SimpleNamespace(
            CreateFileW=unittest.mock.Mock(return_value=native_handle),
            CloseHandle=unittest.mock.Mock(return_value=1),
        )

        def get_file_information(_handle, information):
            information._obj.file_attributes = 0
            return 1

        kernel32.GetFileInformationByHandle = unittest.mock.Mock(
            side_effect=get_file_information
        )
        msvcrt = SimpleNamespace(
            open_osfhandle=unittest.mock.Mock(
                side_effect=OSError("injected handle conversion failure")
            )
        )

        with patch.dict(sys.modules, {"msvcrt": msvcrt}):
            with patch("tools.kickmix_compiler._reject_windows_reparse_components"):
                with patch.object(
                    ctypes,
                    "WinDLL",
                    return_value=kernel32,
                    create=True,
                ):
                    with self.assertRaisesRegex(
                        OSError,
                        "injected handle conversion failure",
                    ):
                        _open_windows_kmx_path(Path("input.kmx"))

        kernel32.CloseHandle.assert_called_once_with(native_handle)

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative opens required")
    def test_input_stays_in_opened_parent_if_parent_path_is_replaced(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            parent = root / "input-dir"
            moved_parent = root / "moved-input-dir"
            replacement = root / "replacement"
            parent.mkdir()
            replacement.mkdir()
            source = parent / "input.kmx"
            source.write_text("X q0\n", encoding="ascii")
            (replacement / source.name).write_text("Z q0\n", encoding="ascii")
            real_open = os.open
            replaced = False

            def replace_parent_before_open(path, flags, *args, **kwargs):
                nonlocal replaced
                if path == source.name and kwargs.get("dir_fd") is not None:
                    replaced = True
                    os.rename(parent, moved_parent)
                    os.symlink(replacement, parent, target_is_directory=True)
                return real_open(path, flags, *args, **kwargs)

            dir_fd_functions = os.supports_dir_fd
            with patch(
                "tools.kickmix_compiler.os.open",
                side_effect=replace_parent_before_open,
            ) as patched_open:
                with patch(
                    "tools.kickmix_compiler.os.supports_dir_fd",
                    dir_fd_functions | {patched_open},
                ):
                    content = _read_kmx_path(source)

            self.assertTrue(replaced)
            self.assertEqual(content, "X q0\n")

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor-relative publication required")
    def test_output_publication_stays_in_opened_directory_if_parent_is_replaced(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            parent = root / "output-dir"
            moved_parent = root / "moved-output-dir"
            replacement = root / "replacement"
            parent.mkdir()
            replacement.mkdir()
            output = parent / "output.kmx"
            real_link = os.link
            replaced = False

            def replace_parent_before_link(source, destination, *args, **kwargs):
                nonlocal replaced
                if kwargs.get("src_dir_fd") is not None and not replaced:
                    replaced = True
                    os.rename(parent, moved_parent)
                    os.symlink(replacement, parent, target_is_directory=True)
                return real_link(source, destination, *args, **kwargs)

            dir_fd_functions = os.supports_dir_fd
            follow_symlink_functions = os.supports_follow_symlinks
            with patch(
                "tools.kickmix_compiler.os.link",
                side_effect=replace_parent_before_link,
            ) as patched_link:
                with patch(
                    "tools.kickmix_compiler.os.supports_dir_fd",
                    dir_fd_functions | {patched_link},
                ):
                    with patch(
                        "tools.kickmix_compiler.os.supports_follow_symlinks",
                        follow_symlink_functions | {patched_link},
                    ):
                        _write_exclusive(output, b"X q0\n")

            self.assertTrue(replaced)
            self.assertEqual((moved_parent / output.name).read_bytes(), b"X q0\n")
            self.assertFalse((replacement / output.name).exists())

    @unittest.skipUnless(os.name == "posix", "POSIX symlink behavior required")
    def test_output_rejects_symlinked_parent_directory(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            real_directory = root / "real"
            real_directory.mkdir()
            alias = root / "alias"
            alias.symlink_to(real_directory, target_is_directory=True)

            with self.assertRaises(OSError):
                _write_exclusive(alias / "output.kmx", b"X q0\n")

            self.assertFalse((real_directory / "output.kmx").exists())

    @unittest.skipUnless(os.name == "posix", "POSIX descriptor cleanup required")
    def test_output_directory_descriptor_closes_when_temporary_cleanup_fails(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "output.kmx"
            real_open = os.open
            real_close = os.close
            supported_dir_fd = os.supports_dir_fd
            supported_follow_symlinks = os.supports_follow_symlinks
            directory_descriptors = []
            active_directory_descriptors = set()

            def record_open(path, flags, *args, **kwargs):
                descriptor = real_open(path, flags, *args, **kwargs)
                if flags & os.O_DIRECTORY:
                    directory_descriptors.append(descriptor)
                    active_directory_descriptors.add(descriptor)
                return descriptor

            def record_close(descriptor):
                active_directory_descriptors.discard(descriptor)
                return real_close(descriptor)

            with patch("tools.kickmix_compiler.os.open", side_effect=record_open) as patched_open:
                with patch("tools.kickmix_compiler.os.close", side_effect=record_close):
                    with patch(
                        "tools.kickmix_compiler.os.link",
                        side_effect=OSError("injected publication failure"),
                    ) as patched_link:
                        with patch(
                            "tools.kickmix_compiler.os.unlink",
                            side_effect=OSError("injected temporary cleanup failure"),
                        ) as patched_unlink:
                            with patch(
                                "tools.kickmix_compiler.os.supports_dir_fd",
                                supported_dir_fd
                                | {patched_open, patched_link, patched_unlink},
                            ):
                                with patch(
                                    "tools.kickmix_compiler.os.supports_follow_symlinks",
                                    supported_follow_symlinks | {patched_link},
                                ):
                                    with self.assertRaisesRegex(
                                        OSError,
                                        "injected temporary cleanup failure",
                                    ):
                                        _write_exclusive(output, b"X q0\n")

            self.assertTrue(directory_descriptors)
            final_directory_descriptor = directory_descriptors[-1]
            self.assertNotIn(final_directory_descriptor, active_directory_descriptors)
            for descriptor in tuple(active_directory_descriptors):
                real_close(descriptor)

    @unittest.skipUnless(os.name == "nt", "Windows reparse-point behavior required")
    def test_cli_rejects_windows_reparse_point_input(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "input.kmx"
            link = root / "link.kmx"
            output = root / "output.kmx"
            source.write_text("X q0\n", encoding="ascii")
            try:
                link.symlink_to(source)
            except OSError as error:
                self.skipTest(f"Windows symlink creation unavailable: {error}")

            with contextlib.redirect_stderr(io.StringIO()):
                status = main([str(link), str(output)])

            self.assertEqual(status, 2)
            self.assertFalse(output.exists())

    @unittest.skipUnless(os.name == "nt", "Windows reparse-point behavior required")
    def test_cli_rejects_windows_reparse_point_parent_directory(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            real_directory = root / "real"
            real_directory.mkdir()
            source = real_directory / "input.kmx"
            source.write_text("X q0\n", encoding="ascii")
            alias = root / "alias"
            try:
                alias.symlink_to(real_directory, target_is_directory=True)
            except OSError as error:
                self.skipTest(f"Windows directory symlink unavailable: {error}")
            output = root / "output.kmx"

            with contextlib.redirect_stderr(io.StringIO()):
                status = main([str(alias / source.name), str(output)])

            self.assertEqual(status, 2)
            self.assertFalse(output.exists())

    @unittest.skipUnless(os.name == "nt", "Windows junction behavior required")
    def test_cli_rejects_windows_junction_output_parent(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "input.kmx"
            source.write_text("X q0\n", encoding="ascii")
            real_directory = root / "real"
            real_directory.mkdir()
            junction = root / "junction"
            created = subprocess.run(
                [
                    "cmd.exe",
                    "/c",
                    "mklink",
                    "/J",
                    str(junction),
                    str(real_directory),
                ],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if created.returncode != 0:
                self.skipTest(
                    f"Windows directory junction unavailable: {created.stderr.strip()}"
                )

            output = junction / "output.kmx"
            stderr = io.StringIO()
            try:
                with contextlib.redirect_stderr(stderr):
                    status = main([str(source), str(output)])
            finally:
                junction.rmdir()

            self.assertEqual(status, 3, stderr.getvalue())
            self.assertFalse((real_directory / "output.kmx").exists())

    @unittest.skipUnless(os.name == "nt", "Windows reparse-point behavior required")
    def test_cli_rejects_windows_reparse_point_output_parent(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "input.kmx"
            source.write_text("X q0\n", encoding="ascii")
            real_directory = root / "real"
            real_directory.mkdir()
            alias = root / "alias"
            try:
                alias.symlink_to(real_directory, target_is_directory=True)
            except OSError as error:
                self.skipTest(f"Windows directory symlink unavailable: {error}")

            with contextlib.redirect_stderr(io.StringIO()):
                status = main([str(source), str(alias / "output.kmx")])

            self.assertEqual(status, 3)
            self.assertFalse((real_directory / "output.kmx").exists())

    @unittest.skipUnless(os.name == "posix" and hasattr(os, "O_DIRECTORY"),
                         "directory fsync is POSIX-only")
    def test_cli_reports_output_that_was_published_before_directory_sync_failure(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "input.kmx"
            output = root / "output.kmx"
            source.write_text("X q0\n", encoding="ascii")
            real_fsync = os.fsync
            calls = 0

            def fail_directory_sync(descriptor):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError("injected directory sync failure")
                return real_fsync(descriptor)

            stderr = io.StringIO()
            with patch("tools.kickmix_compiler.os.fsync", side_effect=fail_directory_sync):
                with contextlib.redirect_stderr(stderr):
                    status = main([str(source), str(output)])

            self.assertEqual(status, 3, stderr.getvalue())
            self.assertIn("output may already be published", stderr.getvalue())
            self.assertEqual(output.read_text(encoding="ascii"), "X q0\n")
            self.assertEqual(set(root.iterdir()), {source, output})


if __name__ == "__main__":
    unittest.main()
