# Typed Circuit IR and Adjacent-Rewrite Design

**Status:** Approved by Yousuf for written specification review.
**Date:** 2026-12-02
**Branch:** `upgrade/quantum-compiler-next-generation`
**Scope:** First independently testable implementation subproject for the
next-generation quantum circuit compiler.

## 1. Intent

Create a small, benchmark-neutral typed in-memory circuit representation and
connect it to the repository's existing KMX parser and adjacent-involution
rewrite. The first slice must improve reuse and testability without claiming
to implement DQI or DFTHC-SOS circuits, modify official verifiers or samples,
run expensive benchmark shots, or replace the verified INVSQRT candidate.

## 2. Current evidence

The existing compiler candidate provides:

- `submission/candidates/compiler-srijon/tools/kickmix_compiler.py`
  with `WireKind`, `Wire`, `Instruction`, `Circuit`, KMX parsing,
  deterministic serialization, register validation, and opcode validation.
- `submission/candidates/compiler-srijon/tools/participant_optimizer.py`
  with an adjacent-involution rewrite.
- `submission/candidates/compiler-srijon/tools/compiler_infrastructure.py`
  with request, artifact, lifecycle, verification, and subprocess contracts.
- `submission/candidates/verification-seyamb/verification/framework/models.py`
  with authority classes and official-PASS evidence constraints.

The bounded existing suites pass:

- INVSQRT candidate: 10 tests.
- DQI isolated work: 84 tests.
- Compiler infrastructure: 144 tests.

No unified typed IR is exposed by the repository.

## 3. Approaches considered

### Option A — Typed IR with a compatibility adapter (selected)

Add a new source package with typed operation, register, and circuit objects.
Adapt the existing KMX parser/writer and adjacent-involution optimizer to the
typed representation. Add a deterministic in-memory compiler API and structural
resource measurements.

Advantages:

- small independently testable module;
- reuses proven parser and optimizer code;
- leaves native Kickmix and official artifacts untouched;
- establishes a future lowering path for native and benchmark-specific circuits.

Costs:

- a compatibility adapter is still required;
- native Kickmix object identity is deliberately excluded from the IR;
- it does not itself optimize a competition benchmark.

### Option B — Native Kickmix-only integration

Build a compiler API around `CircuitBuilder`, `Circuit`, and `Circuit.to_file`.

Advantages:

- fewer serialization adapters;
- direct access to native resource APIs.

Costs:

- tightly couples compiler code to one binary/extension;
- excludes text-KMX parser behavior;
- makes unit testing dependent on the installed native environment.

### Option C — Large rewrite

Immediately build IR, passes, scheduler, optimizer, resource, benchmark,
experiment, reporting, and official verifier subsystems together.

Advantages:

- a complete platform in one conceptual design.

Costs:

- high integration risk;
- no independent verification gate;
- likely to introduce speculative interfaces;
- violates incremental implementation discipline.

Option A is selected.

## 4. Proposed module boundary

The implementation should create a small package, for example
`src/quantum_compiler/`, containing:

- `model.py`: immutable typed IR types.
- `kmx.py`: parser/serializer adapter.
- `passes.py`: pass protocol and adjacent-involution pass.
- `resources.py`: structural metrics.
- `__init__.py`: public exports.

The implementation must not depend on:

- official verifier modules;
- official sample directories;
- Kaggle APIs;
- KMB/KMX candidate binaries;
- external credentials.

## 5. Typed IR contract

Initial supported node types must correspond only to currently bounded KMX
requirements:

- wire kinds: qubit and classical bit;
- register declarations and append operations;
- fixed opcodes such as `X`, `CX`, `CCX`, `Z`, `CZ`, `CCZ`, `Z_POW`,
  `NEG`, `SWAP`, `CSWAP`, `R`, `HMR`, `BIT_INVERT`, `BIT_STORE0`,
  `BIT_STORE1`, `PUSH_CONDITION`, `POP_CONDITION`, and `INFO_TAG`;
- register metadata;
- conditions;
- decimal `Z_POW` exponent text;
- quoted `REGISTER`/`INFO_TAG` text.

The IR must preserve:

- instruction order;
- operands and wire IDs;
- conditions;
- exponent representation;
- register declarations and names;
- quoted metadata.

No instruction may be silently normalized to a semantic approximation. The
compatibility adapter must validate and reject unsupported or ambiguous input.

## 6. Compiler passes

The first pass is adjacent-involution cancellation.

Pass requirements:

- receive an immutable typed circuit;
- return a new immutable typed circuit;
- preserve register metadata and instruction order;
- preserve condition-stack semantics;
- preserve reset/measurement boundaries;
- report before/after structural counts;
- expose pass provenance for reproducibility.

The pass must not initially add:

- arbitrary circuit commutation;
- T synthesis;
- rotation synthesis;
- gate-count search;
- benchmark-specific optimization;
- native Kickmix compilation.

## 7. Serialization contract

The implementation must adapt to the existing KMX parser/writer model:

1. Parse KMX text into typed IR.
2. Run validated typed passes.
3. Serialize typed IR back to canonical KMX text.
4. Round-trip text through parse and serialization.
5. Reject unsupported, malformed, duplicate, or ambiguous input.

The public API must distinguish:

- parse/validate success;
- pass success;
- serialization success;
- resource measurement success.

No estimated score or official pass status may be returned.

## 8. Resource contract

The initial resource report is structural and local:

- qubit count;
- classical-bit count;
- register count;
- instruction count;
- per-opcode counts;
- exact `Z_POW` instruction count;
- no official score;
- no DQI or DFTHC-SOS cost claim.

Resource data must come from the actual typed circuit and must preserve no
estimated/normalized score field.

## 9. Verification and test strategy

Every new public class and function requires tests.

Required test groups:

1. Model construction and immutability.
2. Wire/register/operand validation.
3. KMX parse and typed-IR conversion.
4. Canonical KMX serialization and round-trip.
5. Adjacent-involution cancellation semantics.
6. Condition-stack, metadata, reset, and measurement preservation.
7. Structural resource consistency.
8. CLI or public package entry point if one is added.
9. Regression against existing KMX compiler tests.

Tests must use small bounded circuits. No official verifier or full benchmark
will be invoked as part of this subproject.

## 10. Acceptance criteria

The subproject is complete only if:

- the typed IR public API is documented and imported from the package;
- existing supported KMX instructions round-trip exactly or canonically;
- the rewrite pass preserves semantics on the existing bounded test domain;
- resource counts are derived from the actual IR;
- all focused tests pass;
- relevant existing compiler suites are rerun;
- official verifier/source/sample hashes remain unchanged;
- no credential or protected artifact is staged;
- no KMB/KMX/NPZ/ZIP artifact is committed;
- no official verifier, Kaggle upload, or benchmark run occurs.

## 11. Stop conditions

Stop without implementation if:

- existing KMX semantics are ambiguous;
- native and text representations cannot be separated cleanly;
- test coverage would require unsupported gate semantics;
- official artifacts would need modification;
- a pass could change conditions or measurement semantics;
- protected/private files appear in the staged diff.

## 12. Deferred work

Out of scope for this subproject:

- native Kickmix lowering;
- KMB/KMX binary serialization;
- KMB/KMX native round-trip;
- DQI circuit construction;
- DFTHC-SOS factorization or ANGLE optimization;
- official verifier adapters;
- benchmark submission;
- T synthesis;
- score estimation;
- scheduler and distributed execution.

## 13. Residual unresolved details

- Final source package name and location.
- Whether parser functions should remain in their isolated candidate package
  or be moved by a copy-and-export migration.
- Exact public CLI scope.

These details belong in the implementation plan, not in this spec.
