# DQI-P026 — Independent End-to-End Decoder Audit

## 1. Executive conclusion

**P026 audit disposition: PARTIAL. No reproducible mathematical or
implementation defect was found in the independently checked P025 cases.**

The test-local arithmetic independently reproduces the field reduction,
syndrome sequence, normalized locator product, truncated evaluator, inverse
root mapping, formal derivative, Forney ratio, and final syndrome. The
audited P025 decoder agrees on deterministic cases at weights 0, 1, 2, 5,
34, and 35, including positions 0 and 4094. A deterministic weight-36 case
is not reported as success. Zero syndrome remains a distinct no-error
terminal, and injected failures expose no partial `FullDecodeResult` payload.

**Recommendation: downgrade P025's overall assurance to PARTIAL.** The
independent vectors are strong but do not exhaust all 70-symbol inputs or
all error patterns of weight at most 35; one weight-36 sample does not
establish behavior for every out-of-radius syndrome. No source defect was
reproduced. P025's narrower statement of passing on its tested bounded
classical domain remains supported.

Unexpected injected `RuntimeError`s at pipeline boundaries propagate as
Python exceptions instead of a status-bearing `FullDecodeResult`. This
matches P025's documented choice not to broadly catch unexpected
implementation faults and returns no partial object; callers requiring
uniform status results for internal faults would need a separately
specified error contract.

P026 does not establish a quantum circuit, gate-level or full-decoder
reversibility, official verifier compatibility, hardware execution, or
P008 readiness.

## 2. Scope and exclusions

This audit independently checked the P025 classical syndrome-to-error
integration against P008's repository-transcribed mathematical contracts
and against independent test-local reference operations. Production P020–
P025 source was used only as the system under test and was not changed.

The audit did not implement or modify a decoder stage, quantum circuit,
gate decomposition, phase correction, verifier integration, benchmark
interface, or off-promise behavior. It did not run INVSQRT code.

## 3. Repository baseline and preservation

| Item | Observed before audit | Observed at completion |
|---|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` | Same |
| Branch | `feat/dqi-decoder` | `feat/dqi-decoder` |
| HEAD | `a93ba81850d9a017297f65d254527732b0112fa3` | Same |
| Staged changes | None | None |
| Pre-existing tracked changes | `src/dqi_decoder/iterative_eea.py`, `tests/dqi_decoder/test_iterative_eea.py` | Preserved |
| Pre-existing untracked work | P020–P025 reports, modules/tests, Python caches, and `src/invsqrt_opt/` | Preserved |

Created:

- `tests/dqi_decoder/test_p026_independent_audit.py`
- `docs/research/DQI_P026_INDEPENDENT_END_TO_END_AUDIT_REPORT.md`

No P020–P025 production source, prior report, README, or unrelated file was
modified or deleted. No dependency was added. Nothing was staged, committed,
pushed, reset, cleaned, merged, or deleted.

## 4. Evidence inspected

### Specifications and prior reports

- `docs/research/DQI_P008_REVERSIBLE_DECODER_SPECIFICATION.md`
- P005–P007 classical implementation and independent audit reports
- P019–P025 reports, including the attached P022 report snapshot and the
  corresponding repository report
- The P008/P006/P007 recorded equations and derivations for the field,
  syndrome, locator, evaluator, root search, and Forney recovery

### Live implementation and test files

- Field, polynomial, syndrome, and existing classical decoder:
  `src/dqi_decoder/field.py`, `polynomial.py`, `syndrome.py`, `decoder.py`
- P009–P016 arithmetic/EEA building blocks:
  `reversible_primitives.py`, `reversible_polynomial.py`,
  `reversible_evaluation.py`, `reversible_division.py`,
  `reversible_eea.py`, `iterative_eea.py`
- P020–P025 stages:
  `locator_polynomial.py`, `error_evaluator.py`, `error_locations.py`,
  `error_magnitudes.py`, `full_decoder.py`
- The corresponding `test_*.py` modules for the field, polynomial,
  syndrome, classical decoder, P009–P025 arithmetic and decoder stages,
  including the actual P025 integration tests

## 5. Independent oracle design

The new test module does not call production field, polynomial, syndrome,
locator, evaluator, root, or magnitude helpers to calculate expected
mathematical outputs. It provides:

- Carryless integer polynomial multiplication followed by independent
  long-division reduction modulo `0x1053`.
- Independent repeated-squaring exponentiation and nonzero inversion.
- Low-degree-first convolution and Horner evaluation over that oracle field.
- Direct sparse-error syndrome summation:
  `s_i = XOR_j e_j * alpha^((i+1)j)`.
- Independent locator factor multiplication using `(1, alpha^j)`.
- Independent low-70-coefficient truncation of `S * Lambda`.
- Independent characteristic-two formal derivative and
  `Omega(alpha^-j) / Lambda'(alpha^-j)` evaluation.
- A 4095-point field cycle check, plus direct root evaluations at returned
  inverse points.

The final production syndrome recheck remains part of P025, but the audit
separately compares the returned error and syndrome against the test-local
oracle, so a shared production syndrome bug cannot make the expected result
pass.

## 6. Mathematical convention verification

### 6.1 Field and position points

The live field source uses polynomial-basis GF(2^12), integer modulus
`0x1053` (the degree-12 polynomial
`x^12 + x^6 + x^4 + x + 1`), and `alpha = 0b10`. Independent tests:

- Check `0xFFF * 0xFFF == 0xF8A` using both the test oracle and production
  multiplication.
- Enumerate 4095 distinct nonzero powers of `alpha`, returning to one after
  the cycle.
- Exclude proper orders using all prime factors of 4095 (`3, 5, 7, 13`).
- Compare selected nonzero inverses and reject inverse of zero.

This establishes the tested generator cycle in the quotient representation;
it is not an exhaustive multiplication-table check over all operand pairs.

### 6.2 Syndrome

The repository contract is a 4095-symbol vector and 70 syndromes:

```text
s_i = sum_(j=0)^4094 e_j alpha^((i+1)j), i = 0,...,69
S(z) = sum_(i=0)^69 s_i z^i
```

The audit independently generated 70 coefficients from sparse patterns and
compared them with the live syndrome implementation and with the decoder's
returned error pairs. This checks low-index-first syndrome order and the
`i+1` exponent origin on the tested vectors.

### 6.3 Locator and EEA mapping

The repository convention is a normalized, low-degree-first locator:

```text
Lambda(z) = product_(j:e_j != 0) (1 - alpha^j z)
Lambda(0) = 1
```

In characteristic two, each factor has coefficients `(1, alpha^j)`.
P021 maps the standard `(z^70, S)` EEA's final `t1` coefficient to this
locator after scaling its constant coefficient to one. The independent
factor-product oracle matched P025's exact fixed-width locator for weights
1, 2, 5, 34, and 35. The maximum tested degree is 35 in a 36-slot register.

### 6.4 Evaluator

The verified P022 relation is:

```text
Omega(z) = (S(z) * Lambda(z)) mod z^70
```

The audit independently convolved both polynomials. A direct boundary case
places a nonzero product coefficient at degree 69 and another at degree 70;
the target retains degree 69 and excludes degree 70 while XOR-accumulating
into a preinitialized target. Syndrome, locator, and target inputs remain
unchanged.

### 6.5 Root and position mapping

The source mapping is zero-based `j=0..4094`, with the root test
`Lambda(alpha^-j) == 0`. P023's live implementation visits all 4095 points
and requires exactly `degree(Lambda)` distinct roots before returning.
Independent tests confirm positions 0, 1, and 4094, the inverse exponent,
complete scan count, and rejection of repeated/incomplete roots. The
constant-one locator scans the domain and returns no roots; it is not
confused with P020's zero-syndrome terminal.

### 6.6 Error magnitudes

The P024 equation supported by the syndrome, locator, and key-equation
conventions is:

```text
e_j = Omega(alpha^-j) / Lambda'(alpha^-j)
```

No additional `alpha^j` multiplier or reciprocal is used. In characteristic
two, the formal derivative is
`Lambda'(z) = sum_(k odd) lambda_k z^(k-1)`. The audit independently
evaluates the derivative, numerator, denominator, and field quotient and
compares the recovered mapping to the known input magnitudes for weights
1, 2, 5, 34, and 35. Zero-magnitude coordinates contribute nothing and are
not returned as error locations. A patched zero derivative evaluation
exercises P024's explicit `NoErrorMagnitudes` rejection.

## 7. Component findings

Severity is informational for affirmative evidence; the partial finding is
an evidence-scope limitation, not a reproduced production defect.

| ID | Classification / severity | Component | File and function | Reproduction, expected vs. actual | Recommendation |
|---|---|---|---|---|---|
| P026-01 | PASS / Informational | GF(2^12) basis, reduction, generator | `src/dqi_decoder/field.py`: `multiply`, `power`, `inverse` | P026 field test: independent reduction gives `0xF8A` for `0xFFF * 0xFFF`; the alpha cycle has all 4095 nonzero elements; selected inverses agree and inverse-zero is rejected. | Retain the polynomial-basis representation; do not infer exhaustive multiplication-pair validation. |
| P026-02 | PASS / Informational | Syndrome index and position mapping | `src/dqi_decoder/syndrome.py`: `compute_dqi_syndrome` | Direct sparse summation independently produces the same 70 coefficients and decoded pairs on tested vectors. | Keep the distinction between mathematical syndrome order and any future wire serialization. |
| P026-03 | PASS / Informational | EEA-to-locator output | `src/dqi_decoder/locator_polynomial.py`: `xor_accumulate_error_locator` | Independent factor products match P025's normalized 36-slot locator through tested maximum weight 35. | No correction indicated by this audit. |
| P026-04 | PASS / Informational | Evaluator convolution and truncation | `src/dqi_decoder/error_evaluator.py`: `xor_accumulate_error_evaluator` | Independent convolution matches P025 results; boundary test retains coefficient 69 and excludes coefficient 70 with a nonzero target. | Preserve the exact modulo-`z^70` contract. |
| P026-05 | PASS / Informational | Complete root scan and position mapping | `src/dqi_decoder/error_locations.py`: `evaluate_error_locations` | Independent evaluation confirms expected roots at `alpha^-j`, all 4095 points are reported scanned, and repeated/incomplete roots reject. | No correction indicated by this audit. |
| P026-06 | PASS / Informational | Magnitude formula and mapping | `src/dqi_decoder/error_magnitudes.py`: `recover_error_magnitudes` | Independent derivative and field quotient recover known magnitudes; corrupted evaluator and zero denominator reject. | Keep zero-denominator and zero-magnitude rejection explicit. |
| P026-07 | PASS / Informational | End-to-end result, no-error, reconstruction, preservation | `src/dqi_decoder/full_decoder.py`: `decode_syndrome` | Weights 0, 1, 2, 5, 34, and 35 agree with independent expected vectors; inputs remain unchanged; reconstructed syndrome matches independently. | No production correction indicated by tested evidence. |
| P026-08 | PARTIAL / Low | Coverage of the full declared input domain | `src/dqi_decoder/full_decoder.py`: `decode_syndrome` | The audit checks deterministic vectors and selected boundaries, not all 70-element syndromes or all error patterns. The one weight-36 sample is not a general out-of-radius theorem. | Retain P025's PASS only as scoped to tested behavior; use PARTIAL for overall domain assurance unless a proof or broader independently generated property campaign is supplied. |

Unexpected `RuntimeError` injection at each of the six P025 stage boundaries
(P020 through final syndrome verification) raises that exception to the
caller. No `FullDecodeResult` or partial payload is returned. The expected
behavior for deliberately injected internal faults is explicit propagation;
the current API does not normalize every unexpected implementation fault
into a status value. This is recorded as an interface limitation, not a
mathematical decode failure.

## 8. Adversarial test matrix

| Case | Independent test / expected behavior | Observed |
|---|---|---|
| Zero errors / zero syndrome | P020 no-error terminal; no derived payload | PASS |
| One error at 4094; multiple errors including 0 and 4094 | Exact positions and magnitudes | PASS |
| Adjacent positions and different magnitudes | Exact independent locator, evaluator, and magnitude mapping | PASS |
| Weights 34 and 35 | Successful exact recovery and independent syndrome reconstruction | PASS |
| Deterministic weight-36 vector | Failure or, if successful, must independently reconstruct and have weight at most 35 | `decoding_failure`; no partial output |
| Zero magnitude | Does not create a location or nonzero error symbol | PASS |
| Repeated/incomplete roots | Reject; do not return a partial root list | PASS |
| Constant-one locator | No roots, distinct from no-error syndrome terminal | PASS |
| Invalid normalization, field coefficient, syndrome width | Reject explicitly without payload | PASS |
| Evaluator corruption and degree-70 boundary | Reject inconsistency; retain only degrees 0–69 | PASS |
| Zero derivative denominator | Reject as `NoErrorMagnitudes` | PASS, using injected zero evaluation |
| Mutable list / immutable tuple inputs | Same mathematical result; mutable source unchanged | PASS |
| Repeated execution | Deterministic result | PASS |
| Unexpected exception at each stage | Propagate explicitly; no partial returned result | PASS |

## 9. Differential and metamorphic results

- Independently encoded sparse patterns decode to the same position/magnitude
  pairs and full 4095-symbol vector.
- The test-local reconstructed syndrome from output pairs equals the
  independently generated input syndrome.
- The repository's production syndrome recomputation also agrees, but is
  not used as the expected-value oracle.
- Equivalent list and tuple representations of the same 70 coefficients
  produce equal results; the list is not mutated.
- Repeated calls produce equal immutable results.
- Zero syndrome stays on the no-error branch and has no locator/evaluator.
- The deterministic weight-36 sample is not accepted as a successful
  bounded decode. No statement is made about every over-radius syndrome.
- Existing P025 failure injections for corrupted evaluator, incomplete
  roots, duplicate magnitude mapping, and final syndrome mismatch remain
  fail-closed; the P026 stage-fault checks add explicit unexpected-exception
  coverage.

## 10. Exhaustive versus sampled evidence

| Evidence class | Actual coverage |
|---|---|
| Exhaustive reduced-field audit in P026 | None claimed |
| Exhaustive full field multiplication table | Not performed |
| Exhaustive nonzero `alpha` position cycle | All 4095 nonzero powers enumerated and checked for uniqueness/order |
| Deterministic GF(2^12) vectors | Weights 0, 1, 2, 5, 34, 35; selected endpoints, adjacency, wide separation, and varied nonzero magnitudes |
| Direct evaluator boundary | Product coefficients 69 and 70 checked |
| Hand-constructed adversarial vectors | Repeated locator, constant-one locator, invalid fields/widths, corrupted evaluator, zero denominator, and one weight-36 pattern |
| Exhaustive DQI syndrome/error-pattern domain | Not performed |

No deterministic sample is described as exhaustive over GF(2^12), all
positions, all bounded error patterns, or all possible syndrome tuples.

## 11. Exact validation results

Final validation used Python's `unittest`; all final commands below passed
with zero failures, errors, or skipped tests.

| Scope | Command | Result |
|---|---|---|
| P026 focused tests | Counting runner below | 12 tests, 12 subtests, 0 failures, 0 errors, 0 skipped; 21.521 s |
| P005–P025 regression | `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:tests/dqi_decoder python -` with the selector runner below | 165 tests, 5,658 subtests, 0 failures, 0 errors, 0 skipped; 95.817 s |
| Complete DQI package | Discovery runner below | 177 tests, 5,670 subtests, 0 failures, 0 errors, 0 skipped; 106.478 s |

Focused P026 command:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python - <<'PY'
import sys
import time
import unittest

class CountingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.subtests_run = 0
    def addSubTest(self, test, subtest, err):
        self.subtests_run += 1
        super().addSubTest(test, subtest, err)

suite = unittest.defaultTestLoader.discover(
    'tests/dqi_decoder', pattern='test_p026_independent_audit.py'
)
started = time.perf_counter()
result = unittest.TextTestRunner(
    stream=sys.stdout, verbosity=1, resultclass=CountingResult
).run(suite)
elapsed = time.perf_counter() - started
print(
    f'P026 focused: tests={result.testsRun}, '
    f'subtests={result.subtests_run}, failures={len(result.failures)}, '
    f'errors={len(result.errors)}, skipped={len(result.skipped)}, '
    f'runtime={elapsed:.3f}s'
)
sys.exit(not result.wasSuccessful())
PY
```

P005–P025 regression command:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:tests/dqi_decoder python - <<'PY'
import sys
import time
import unittest

class CountingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.subtests_run = 0
    def addSubTest(self, test, subtest, err):
        self.subtests_run += 1
        super().addSubTest(test, subtest, err)

selectors = (
    'test_reversible_primitives', 'test_reversible_polynomial',
    'test_reversible_evaluation', 'test_reversible_division',
    'test_reversible_eea', 'test_iterative_eea', 'test_locator_polynomial',
    'test_error_evaluator', 'test_error_locations', 'test_error_magnitudes',
    'test_full_decoder', 'test_field', 'test_polynomial', 'test_syndrome',
    'test_decoder',
)
suite = unittest.defaultTestLoader.loadTestsFromNames(selectors, module=None)
started = time.perf_counter()
result = unittest.TextTestRunner(
    stream=sys.stdout, verbosity=1, resultclass=CountingResult
).run(suite)
elapsed = time.perf_counter() - started
print(
    f'P005-P025 regression: tests={result.testsRun}, '
    f'subtests={result.subtests_run}, failures={len(result.failures)}, '
    f'errors={len(result.errors)}, skipped={len(result.skipped)}, '
    f'runtime={elapsed:.3f}s'
)
sys.exit(not result.wasSuccessful())
PY
```

Complete DQI package command:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python - <<'PY'
import sys
import time
import unittest

class CountingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.subtests_run = 0
    def addSubTest(self, test, subtest, err):
        self.subtests_run += 1
        super().addSubTest(test, subtest, err)

suite = unittest.defaultTestLoader.discover('tests/dqi_decoder')
started = time.perf_counter()
result = unittest.TextTestRunner(
    stream=sys.stdout, verbosity=1, resultclass=CountingResult
).run(suite)
elapsed = time.perf_counter() - started
print(
    f'Complete DQI suite: tests={result.testsRun}, '
    f'subtests={result.subtests_run}, failures={len(result.failures)}, '
    f'errors={len(result.errors)}, skipped={len(result.skipped)}, '
    f'runtime={elapsed:.3f}s'
)
sys.exit(not result.wasSuccessful())
PY
```

Syntax validation:

```sh
PYTHONPYCACHEPREFIX=/tmp/p026-pycache python -m py_compile \
  tests/dqi_decoder/test_p026_independent_audit.py \
  src/dqi_decoder/full_decoder.py src/dqi_decoder/field.py \
  src/dqi_decoder/syndrome.py src/dqi_decoder/locator_polynomial.py \
  src/dqi_decoder/error_evaluator.py src/dqi_decoder/error_locations.py \
  src/dqi_decoder/error_magnitudes.py src/dqi_decoder/iterative_eea.py \
  src/dqi_decoder/polynomial.py
```

The syntax check passed. `git diff --check` passed, and no trailing
whitespace was found in the new test or this report.

Initial audit-test runs exposed only test-oracle defects: an invalid
12-bit fixture value (`0x1052`) and a reference derivative that compacted
odd-degree coefficients instead of retaining their `z^(k-1)` positions.
Both were corrected. The compacted derivative caused false expected-value
failures in multi-error vectors; after correction, the independent
derivative/magnitude oracle agrees with the known patterns. No production
failure was reproduced by these test-authoring corrections.

## 12. Findings, limitations, and remediation

No reproducible P020–P025 mathematical or implementation defect was found
in the tested vectors. No production remediation is requested or authorized
by this audit.

The evidence remains finite and deterministic. P025's reported PASS should
be read as scoped to the tested bounded classical integration, not as proof
that every legal syndrome is decoded or that every invalid/off-promise
syndrome is classified in a particular way. The isolated weight-36 result
does not imply universal rejection beyond the correction radius.

Unexpected runtime faults are deliberately not hidden by a broad catch.
They propagate and expose no partial result. If callers need all internal
faults represented as `FullDecodeResult`, specify a narrow, explicit
exception-to-status contract in a separate change.

The following remain outside this audit's evidence:

- A quantum circuit or gate-level reversible implementation.
- Reversibility of the complete decoder, including phase handling and
  workspace cleanup.
- Official verifier compatibility, wire serialization, hardware execution,
  or benchmark readiness.
- P008 readiness.
