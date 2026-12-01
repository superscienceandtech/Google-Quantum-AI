# Typed Circuit IR and Adjacent-Rewrite Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a typed, benchmark-neutral KMX circuit IR, KMX compatibility adapter, adjacent-involution pass, structural resource API, and bounded tests without touching official verifiers or samples.

**Architecture:** Reuse the existing KMX parser/writer and adjacent-involution optimizer as compatibility primitives, expose them through immutable typed IR objects, and keep native Kickmix, official verifier, and benchmark scoring concerns outside the package.

**Tech Stack:** Python 3.13, standard-library `dataclasses`/`enum`/`unittest`, existing `submission/candidates/compiler-srijon/tools/kickmix_compiler.py`, existing `participant_optimizer.py`.

**Spec:** `docs/superpowers/specs/2026-12-02-typed-circuit-ir-and-adjacent-rewrite-design.md`

## Global Constraints

- No official verifier or official sample may be modified or invoked.
- No Kaggle API, credentials, KMB/KMX artifact, NPZ artifact, or ZIP may be committed.
- No DQI or DFTHC-SOS circuit implementation is in scope.
- No benchmark, score, or official-pass field may be returned by the IR or resource API.
- The implementation must use immutable typed objects for the public IR.
- Existing KMX semantics and condition-stack behavior must be preserved.
- The public package is `src/quantum_compiler/`.
- Tests must be runnable with `python -m unittest`, without installing pytest.
- Native Kickmix is not required for focused model, parser, pass, and resource tests.
- Every public function/class requires focused tests.

## Review Focus

- Malformed Unicode, quoted text, conditions, and `Z_POW` exponent strings must fail before serialization rather than silently normalize.
- Repeated or metadata-conflicting register declarations must be rejected consistently.
- Adjacent cancellation must not cross metadata, reset/measurement boundaries, or condition-stack changes.
- Resource counts must match the typed circuit, not an input text or stale cache.
- Round-trip behavior must preserve register metadata and instruction order or report an exact canonical form.

---

## Task 1: Create Typed IR Model

**Files:**
- Create: `src/quantum_compiler/__init__.py`
- Create: `src/quantum_compiler/model.py`
- Create: `tests/test_quantum_compiler/test_model.py`

**Interfaces:**
- Consumes: Python standard library.
- Produces:
  - `WireKind(str, Enum)` with `QUBIT = "q"` and `BIT = "b"`
  - `Wire(kind: WireKind, index: int)`
  - `Instruction(opcode: str, operands: tuple[Wire, ...] = (), condition: int | None = None, exponent: str | None = None, text: str | None = None)`
  - `Circuit(instructions: tuple[Instruction, ...])`
  - `QuantumCompilerError(ValueError)`

**Exact behavior:**

- `Wire` rejects negative indices and non-integer indices.
- `Instruction` rejects unsupported opcodes, repeated operands for multi-qubit
  opcodes, conditions on invalid opcodes, and non-decimal `Z_POW` exponent text.
- `Circuit` accepts only immutable tuples of `Instruction`.
- Public dataclasses are frozen.
- A `register_count` property is not required in Task 1.

- [ ] **Step 1: Write model tests before implementation**

```python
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
        with self.assertRaises(QuantumCompilerError):
            circuit.instructions.append(x)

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


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the model test and verify it fails**

Run:

```bash
PYTHONPATH=src python -m unittest discover -s tests/test_quantum_compiler -p 'test_model.py' -v
```

Expected: import failure for `quantum_compiler.model`.

- [ ] **Step 3: Implement the frozen typed model**

Create `src/quantum_compiler/model.py` with the exact public types above.
Use `QuantumCompilerError` for all public validation failures. Implement only
the opcode/operand validation needed by the existing supported KMX instruction
families. Do not add native Kickmix types.

- [ ] **Step 4: Export the model API**

Create `src/quantum_compiler/__init__.py` exporting `Circuit`,
`Instruction`, `QuantumCompilerError`, `Wire`, and `WireKind`.

- [ ] **Step 5: Run the model test and verify it passes**

Run:

```bash
PYTHONPATH=src python -m unittest discover -s tests/test_quantum_compiler -p 'test_model.py' -v
```

Expected: 3 tests pass.

- [ ] **Step 6: Commit Task 1**

```bash
git add src/quantum_compiler/__init__.py src/quantum_compiler/model.py tests/test_quantum_compiler/test_model.py
git diff --cached --check
git diff --cached --stat
git commit -m "feat: add typed quantum circuit IR"
```

## Task 2: Add KMX Parse/Serialize Compatibility Adapter

**Files:**
- Create: `src/quantum_compiler/kmx.py`
- Modify: `src/quantum_compiler/__init__.py`
- Create: `tests/test_quantum_compiler/test_kmx.py`

**Interfaces:**
- Consumes: existing `parse_kmx(text) -> KmxCircuit` and
  `serialize_kmx(circuit) -> str` public functions from
  `submission/candidates/compiler-srijon/tools/kickmix_compiler.py`.
- Produces:
  - `parse_kmx(text: str) -> Circuit`
  - `serialize_kmx(circuit: Circuit) -> str`
  - `KmxAdapterError(ValueError)`

`parse_kmx` and `serialize_kmx` are adapter names. They convert existing KMX
parser dataclasses to and from the typed IR; they do not call Kickmix or
official verifiers.

- [ ] **Step 1: Write round-trip and malformed-input tests**

```python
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
        circuit = parse_kmx('REGISTER r0 "named"\nAPPEND_TO_REGISTER q3 r0\n')
        rendered = serialize_kmx(circuit)
        reparsed = parse_kmx(rendered)
        self.assertEqual(reparsed, circuit)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the adapter test and verify it fails**

Run:

```bash
PYTHONPATH=submission/candidates/compiler-srijon:src python -m unittest discover -s tests/test_quantum_compiler -p 'test_kmx.py' -v
```

Expected: import failure for `quantum_compiler.kmx`.

- [ ] **Step 3: Implement bidirectional conversion**

Create `src/quantum_compiler/kmx.py`. Add a compatibility import from
`tools.kickmix_compiler` for `Circuit`, `Instruction`, `Wire`, `WireKind`,
`parse_kmx` (existing name), `serialize_kmx` (existing name), and
`KmxSyntaxError`.

Map every existing supported opcode and operand:

- existing `WireKind` to typed `WireKind`;
- existing `Instruction` to typed `Instruction`;
- existing `Circuit` to typed `Circuit`;
- typed values back to existing parser dataclasses;
- all parser/validation errors to `KmxAdapterError`.

Do not call the native Kickmix extension and do not load a KMB/KMX file.

- [ ] **Step 4: Export adapter functions**

Update `src/quantum_compiler/__init__.py` with `KmxAdapterError`,
`parse_kmx`, and `serialize_kmx`.

- [ ] **Step 5: Run the adapter tests and verify they pass**

Run:

```bash
PYTHONPATH=submission/candidates/compiler-srijon:src python -m unittest discover -s tests/test_quantum_compiler -p 'test_kmx.py' -v
```

Expected: 3 tests pass.

- [ ] **Step 6: Commit Task 2**

```bash
git add src/quantum_compiler/__init__.py src/quantum_compiler/kmx.py tests/test_quantum_compiler/test_kmx.py
git diff --cached --check
git diff --cached --stat
git commit -m "feat: add typed KMX compatibility adapter"
```

## Task 3: Add Adjacent-Involution Compiler Pass

**Files:**
- Create: `src/quantum_compiler/passes.py`
- Create: `tests/test_quantum_compiler/test_passes.py`

**Interfaces:**
- Consumes: typed `Circuit` and existing
  `cancel_adjacent_involutions` semantics.
- Produces:
  - `PassResult(circuit: Circuit, canceled_pairs: int)`
  - `cancel_adjacent_involutions(circuit: Circuit) -> PassResult`
  - `PassProtocol` with `run(circuit: Circuit) -> PassResult`

- [ ] **Step 1: Write pass tests before implementation**

```python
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

    def test_condition_changes_and_self_conditioned_bit_invert_are_preserved(self) -> None:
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


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the pass tests and verify they fail**

Run:

```bash
PYTHONPATH=submission/candidates/compiler-srijon:src python -m unittest discover -s tests/test_quantum_compiler -p 'test_passes.py' -v
```

Expected: import failure for `quantum_compiler.passes`.

- [ ] **Step 3: Implement typed pass conversion**

Create `src/quantum_compiler/passes.py`. Convert typed instructions/circuit to
existing parser dataclasses, call
`participant_optimizer.cancel_adjacent_involutions`, and convert the result
back to typed IR. Preserve a fixed copy of the original input and never mutate
it. Reject type mismatches with `QuantumCompilerError`.

The pass may not cancel `BIT_INVERT` when it is self-conditioned. It may not
cross `PUSH_CONDITION`, `POP_CONDITION`, `HMR`, or `BIT_STORE0/BIT_STORE1`
boundaries.

- [ ] **Step 4: Run pass tests and verify they pass**

Run:

```bash
PYTHONPATH=submission/candidates/compiler-srijon:src python -m unittest discover -s tests/test_quantum_compiler -p 'test_passes.py' -v
```

Expected: 3 tests pass.

- [ ] **Step 5: Commit Task 3**

```bash
git add src/quantum_compiler/passes.py tests/test_quantum_compiler/test_passes.py
git diff --cached --check
git diff --cached --stat
git commit -m "feat: add adjacent involution compiler pass"
```

## Task 4: Add Structural Resource API and Public Exports

**Files:**
- Create: `src/quantum_compiler/resources.py`
- Modify: `src/quantum_compiler/__init__.py`
- Create: `tests/test_quantum_compiler/test_resources.py`

**Interfaces:**
- Produces:
  - `StructuralResources(frozen dataclass)`
  - `StructuralResources.to_dict() -> dict[str, object]`
  - `measure_resources(circuit: Circuit) -> StructuralResources`

Fields:

```python
qubit_count: int
bit_count: int
register_count: int
instruction_count: int
opcode_counts: dict[str, int]
z_pow_count: int
```

- [ ] **Step 1: Write resource tests before implementation**

```python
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
        from quantum_compiler.resources import measure_resources
        with self.assertRaises(TypeError):
            measure_resources(object())


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the resource test and verify it fails**

Run:

```bash
PYTHONPATH=src python -m unittest discover -s tests/test_quantum_compiler -p 'test_resources.py' -v
```

Expected: import failure for `quantum_compiler.resources`.

- [ ] **Step 3: Implement resource measurement and exports**

Create `src/quantum_compiler/resources.py`. Count distinct qubit and bit wire
IDs, register declarations, instructions, opcode frequencies, and `Z_POW`
instructions. The resource report must have no score or pass field.

Update `src/quantum_compiler/__init__.py` to export
`StructuralResources`, `measure_resources`, and `PassResult` only if pass types
are part of the public API.

- [ ] **Step 4: Run resource tests and verify they pass**

Run:

```bash
PYTHONPATH=src python -m unittest discover -s tests/test_quantum_compiler -p 'test_resources.py' -v
```

Expected: 2 tests pass.

- [ ] **Step 5: Commit Task 4**

```bash
git add src/quantum_compiler/__init__.py src/quantum_compiler/resources.py tests/test_quantum_compiler/test_resources.py
git diff --cached --check
git diff --cached --stat
git commit -m "feat: add structural quantum circuit resources"
```

## Task 5: Add End-to-End Integration and Regression Checks

**Files:**
- Create: `tests/test_quantum_compiler/test_integration.py`
- Run existing:
  `submission/candidates/compiler-srijon/tests/test_kickmix_compiler.py`
  and `submission/candidates/compiler-srijon/tests/test_compiler_infrastructure.py`

**Interfaces:**
- Consumes: all public typed-IR APIs.
- Produces: one focused end-to-end parse/pass/serialize/resource test.

- [ ] **Step 1: Write integration test**

```python
import unittest

from quantum_compiler import (
    measure_resources,
    parse_kmx,
    serialize_kmx,
)
from quantum_compiler.passes import cancel_adjacent_involutions


class QuantumCompilerIntegrationTests(unittest.TestCase):
    def test_parse_optimize_serialize_and_measure(self) -> None:
        text = "X q0\nX q0\nZ_POW q0 0.25\n"
        circuit = parse_kmx(text)
        optimized = cancel_adjacent_involutions(circuit)
        rendered = serialize_kmx(optimized.circuit)
        reparsed = parse_kmx(rendered)
        resources = measure_resources(reparsed)

        self.assertEqual(rendered, "Z_POW q0 0.25\n")
        self.assertEqual(resources.instruction_count, 1)
        self.assertEqual(resources.opcode_counts, {"Z_POW": 1})
        self.assertEqual(resources.z_pow_count, 1)
        self.assertEqual(optimized.canceled_pairs, 1)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run integration test and verify it fails before implementation**

Run:

```bash
PYTHONPATH=submission/candidates/compiler-srijon:src python -m unittest discover -s tests/test_quantum_compiler -p 'test_integration.py' -v
```

Expected: missing public API or module failure.

- [ ] **Step 3: Implement only integration fixes identified by the test**

Fix package exports or conversion gaps. Do not add benchmark-specific behavior,
native lowering, official verifier adapters, or score fields.

- [ ] **Step 4: Run the full focused suite**

Run:

```bash
PYTHONPATH=submission/candidates/compiler-srijon:src python -m unittest discover -s tests/test_quantum_compiler -v
```

Expected: all focused IR tests pass.

- [ ] **Step 5: Run relevant existing compiler regressions**

Run:

```bash
cd submission/candidates/compiler-srijon
env PYTHONPATH=. /home/yousuf/.venvs/gqai/bin/python -m unittest discover -s tests -p 'test_kickmix_compiler.py' -v
env PYTHONPATH=. /home/yousuf/.venvs/gqai/bin/python -m unittest discover -s tests -p 'test_compiler_infrastructure.py' -v
```

Expected: 144 existing compiler tests and all kickmix/compiler tests pass.
Note exact final counts if test selection changes.

- [ ] **Step 6: Perform final integrity checks**

Run:

```bash
git diff --check
git status --short --branch
git diff --stat
git diff --name-only
```

Confirm:

- no official verifier or sample file is modified;
- no external asset is staged;
- no credential file is staged;
- no KMB, KMX, NPZ, or ZIP is staged;
- no official verifier, Kaggle API, or benchmark process was run.

- [ ] **Step 7: Commit the integration test**

```bash
git add tests/test_quantum_compiler/test_integration.py
git diff --cached --check
git diff --cached --stat
git commit -m "test: add quantum compiler IR integration"
```

Do not commit if protected or generated files appear in the staged diff.

## Final Delivery

Before implementation execution, Yousuf will review this plan and select
`Subagent-driven` or `Native`. No implementation starts until that approval is
recorded.
