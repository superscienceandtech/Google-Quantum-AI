# DQI-P032 — Decoder Contract Integration and End-to-End Failure Semantics Audit

## 1. Executive summary and overall result

P032 audited the post-P031 classical DQI decoder contract from a fixed-width
70-symbol syndrome input through its public result or exception. The audit
found that the live source follows the documented field, syndrome, EEA,
locator, evaluator, root, and magnitude conventions on the inspected path.
The final public `"decoded"` result is constructed only after a 4095-symbol
candidate vector reproduces the input syndrome. Zero syndrome remains a
separate P020 `"no_error"` outcome.

The P031 typed exception boundary is present in the current repository:

- Invalid external sequence shape or field values return
  `"unsupported_input"` or `"invalid_input"`.
- Typed no-locator, no-root-set, or no-magnitude outcomes return
  `"decoding_failure"`.
- The explicit P024 evaluator/product mismatch returns
  `"verification_failure"`.
- Explicit output-contract inconsistencies and a returned syndrome mismatch
  return `"verification_failure"`.
- Generic internal `TypeError`/`ValueError`, `EEAInvariantError`, and
  unexpected runtime exceptions propagate rather than being relabeled as
  mathematical failures.
- Failure results carry no derived decode payload; a propagated exception
  yields no `FullDecodeResult`.

The off-promise counterexample `S(z)=z^35` still follows the expected typed
P021 no-locator path and returns a payload-free `"decoding_failure"`.
Independent tests verify representative sparse patterns at weights
0, 1, 2, 34, and 35, including locator, evaluator, roots, magnitudes, and
syndrome reconstruction where those outputs are defined. The complete DQI
suite passed.

No reproducible integration defect was found. This is not a universal proof
of the live implementation for every promised syndrome. In particular,
arbitrary valid 70-coefficient tuples are not all known to be in the P008
promised set, and the API does not provide a general membership certificate.
An out-of-radius source pattern may have a valid in-radius syndrome
explanation; its original weight cannot be inferred merely from a successful
decode.

**Overall P025/full-decoder assurance remains PARTIAL.** Mathematical
arguments, source inspection, and finite independent testing support the
bounded classical behavior, but the complete GF(2^12) production domain is
not exhaustively tested and no machine-checked source-refinement proof
exists. No quantum circuit, gate-level reversibility, official verifier
compatibility, hardware execution, or P008 readiness is established.

## 2. Repository state and inspected evidence

### 2.1 Baseline and preservation

| Item | At start | At completion |
|---|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` | Same |
| Branch | `feat/dqi-decoder` | `feat/dqi-decoder` |
| HEAD | `a93ba81850d9a017297f65d254527732b0112fa3` | Same |
| Staged paths | None | None |
| Tracked modifications | `src/dqi_decoder/iterative_eea.py`, `tests/dqi_decoder/test_iterative_eea.py` | Preserved unchanged |
| Existing untracked work | P020–P031 reports and implementations/tests, caches, `src/invsqrt_opt/`, and other DQI artifacts | Preserved; P032 report added |

Created:

- `docs/research/DQI_P032_DECODER_CONTRACT_INTEGRATION_AUDIT.md`

Modified:

- No existing source, test, or historical report.

Deleted:

- None.

No Git operation other than read-only status/diff checks was performed. No
files were staged, committed, pushed, switched, reset, cleaned, or deleted.
The P020–P031 artifacts, INVSQRT directory, caches, and the two pre-existing
tracked modifications were preserved.

### 2.2 Reports and source inspected

All required P008 and P020–P031 report files were present and inspected in
the current repository:

- `docs/research/DQI_P008_REVERSIBLE_DECODER_SPECIFICATION.md`
- `docs/research/DQI_P020_ZERO_SYNDROME_HANDLING_REPORT.md`
- `docs/research/DQI_P021_ERROR_LOCATOR_POLYNOMIAL_REPORT.md`
- `docs/research/DQI_P022_ERROR_EVALUATOR_POLYNOMIAL_REPORT.md`
- `docs/research/DQI_P023_ERROR_LOCATION_ROOT_EVALUATION_REPORT.md`
- `docs/research/DQI_P024_ERROR_MAGNITUDE_COMPUTATION_REPORT.md`
- `docs/research/DQI_P025_FULL_DECODER_INTEGRATION_REPORT.md`
- `docs/research/DQI_P026_INDEPENDENT_END_TO_END_AUDIT_REPORT.md`
- `docs/research/DQI_P027_ASSURANCE_GAP_CLOSURE_REPORT.md`
- `docs/research/DQI_P028_FORMAL_MATHEMATICAL_CORRECTNESS_SPECIFICATION.md`
- `docs/research/DQI_P029_BOUNDED_EEA_LOCATOR_CORRECTNESS_AUDIT.md`
- `docs/research/DQI_P030_EEA_IMPLEMENTATION_CORRESPONDENCE_AUDIT.md`
- `docs/research/DQI_P031_FAILURE_TAXONOMY_AND_EXCEPTION_BOUNDARY_AUDIT.md`

P001–P007 artifacts were not required as primary P032 evidence. The
repository contained P001–P031 report files; no required P008 or P020–P031
report was unavailable.

Inspected source:

- `src/dqi_decoder/field.py`
- `src/dqi_decoder/syndrome.py`
- `src/dqi_decoder/polynomial.py`
- `src/dqi_decoder/decoder.py`
- `src/dqi_decoder/iterative_eea.py`
- `src/dqi_decoder/locator_polynomial.py`
- `src/dqi_decoder/error_evaluator.py`
- `src/dqi_decoder/error_locations.py`
- `src/dqi_decoder/error_magnitudes.py`
- `src/dqi_decoder/full_decoder.py`

Inspected relevant tests:

- `tests/dqi_decoder/test_full_decoder.py`
- `tests/dqi_decoder/test_iterative_eea.py`
- `tests/dqi_decoder/test_locator_polynomial.py`
- `tests/dqi_decoder/test_error_evaluator.py`
- `tests/dqi_decoder/test_error_locations.py`
- `tests/dqi_decoder/test_error_magnitudes.py`
- `tests/dqi_decoder/test_p026_independent_audit.py`
- `tests/dqi_decoder/test_p027_assurance_gap_closure.py`

The project also retains the earlier monolithic classical API in
`src/dqi_decoder/decoder.py`; it is not the implementation called by
`decode_syndrome`. The P025 API composes the P020–P024 components directly.

## 3. Unified mathematical contract

### 3.1 Field and representation

The field module defines polynomial-basis GF(2^12) using modulus
`0x1053`, representing

```text
a^12 + a^6 + a^4 + a + 1.
```

Field elements are Python integers `0..4095`; bit `k` stores the
coefficient of `a^k`. Addition is XOR. `field.multiply` performs
carryless multiplication with reduction; `field.inverse` rejects zero.
The selected position generator is `alpha=2`, with the repository reports
recording order 4095. This integer basis is the mathematical in-memory
representation, not an official circuit-wire serialization.

### 3.2 Syndrome, promised domain, and zero case

For `e=(e_0,...,e_4094)` the specified syndrome is

```text
s_i = sum_(j=0)^4094 e_j alpha^((i+1)j), i=0,...,69
S(z) = sum_(i=0)^69 s_i z^i.
```

The output contains exactly 70 values; coefficient tuple index `i` is the
coefficient of `z^i` (low-degree first). `syndrome.compute_dqi_syndrome`
implements the sum using Horner evaluation for each `i+1`.

P008 states the `[4095,4025,71]` code/minimum distance and correction radius
35. Its promised syndrome set is

```text
D = { B^T e : e in GF(2^12)^4095 and wt(e) <= 35 }.
```

On `D`, the bounded-weight representative is unique. This is the
mathematical decoding promise; it is not an assertion that every arbitrary
70-element field tuple is promised or decodable.

The all-zero syndrome maps to the zero error vector within the promised
domain. P020 handles it as a distinct `ZeroSyndromeTerminal` with
`terminal_outcome="no_error"` and no EEA state or derived locator,
evaluator, locations, magnitudes, or error vector. P025 validates that
terminal before returning public status `"no_error"`.

### 3.3 EEA and locator

For a nonzero syndrome polynomial, P018 initializes:

```text
(r0,r1,s0,s1,t0,t1) = (z^70,S,1,0,0,1)
```

with register widths `(71,70,35,35,36,36)`. Each active step divides
`r0=q*r1+r2` and updates the characteristic-two Bézout coefficients:

```text
s2 = s0 + q*s1
t2 = t0 + q*t1.
```

It stops when the current remainder is zero or has degree below 35, with
at most 35 active rounds. The source checks Bézout identities, degree
decrease, output widths, zero high coefficient windows, and modeled output
cleanup. P029 gives a hand-derived theorem that, for nonzero
error-generated syndromes with error weight at most 35, final current `t1`
is a nonzero scalar multiple of the DQI locator. This proof is conditional
on the stated field/code conventions and is not machine-checked.

The locator convention is

```text
Lambda(z) = product_(j in error support) (1 - alpha^j z),
```

which in characteristic two has low-first factor coefficients `(1,
alpha^j)`. P021 selects final `t1`, scales it by the inverse of its
constant coefficient, and produces a fixed 36-slot polynomial with
constant term one. A zero constant term is rejected as the typed
`NoErrorLocator`, not normalized with a fabricated value.

### 3.4 Evaluator, positions, and magnitudes

P022 computes the canonical remainder

```text
Omega(z) = (S(z) * Lambda(z)) mod z^70.
```

It forms the full convolution before retaining coefficients 0–69; no
additional evaluator normalization is applied.

P023 searches all zero-based positions `j=0..4094` at `alpha^(-j)` and
requires the number of distinct roots to equal the locator degree, up to
35. A missing, incomplete, or repeated root set raises
`NoErrorLocations`, with no partial position list returned.

P024's source-supported magnitude formula is

```text
e_j = Omega(alpha^(-j)) / Lambda'(alpha^(-j))
```

in GF(2^12), with the formal derivative in characteristic two. Zero
denominators or zero magnitudes are rejected; magnitudes are field-element
integers without conversion. A malformed or inconsistent input contract
can raise its validation exceptions; the public pipeline does not broadly
convert these into mathematical decoding failures.

### 3.5 Success condition

P025 validates positions and magnitudes, constructs a fresh 4095-slot
candidate error vector, recomputes all 70 syndromes, and compares the
tuple exactly with the validated input. Only after equality does it create
`FullDecodeResult(status="decoded", ...)`.

Consequently, a decoded result is a returned bounded-weight witness whose
syndrome agrees under the production syndrome routine. It does not identify
the weight of an unknown source pattern that produced the same syndrome.
The result proves neither that the original source pattern was within
radius 35 nor that every valid input syndrome is decodable.

## 4. End-to-end implementation and data-flow trace

1. `decode_syndrome` calls `_validate_syndrome`. Non-string `Sequence`
   inputs of exactly 70 values are copied to an immutable tuple and each
   field element is validated.
2. The P018/P020 controller receives that tuple. Zero returns the separate
   terminal. Nonzero input constructs the standard EEA state and a bounded
   trace.
3. P025 checks the zero terminal's fields or, for nonzero input, checks the
   EEA result type and retained syndrome.
4. P021 validates the EEA result and accumulates the normalized final-`t1`
   locator into a new 36-slot target.
5. P022 takes the preserved 70-symbol syndrome and P021 locator, computes
   the full product, truncates at `z^70`, and returns a new 70-slot
   evaluator target.
6. P023 scans the full position domain and returns a complete ordered root
   tuple only if the root count equals the locator degree.
7. P024 validates the syndrome, locator, evaluator, and P023 result; checks
   the evaluator product and roots; computes magnitudes from the derivative
   ratio; and returns a complete immutable mapping.
8. P025 checks cross-stage value preservation, complete location/magnitude
   agreement, position bounds, magnitude validity, and the 35-location
   capacity. It constructs a local error vector.
9. P025 recomputes the syndrome. A mismatch returns
   `"verification_failure"`; an exception propagates. A matching tuple
   permits construction of the final `"decoded"` result.

All polynomial registers passed between stages use low-degree-first order.
The fixed widths are 70 for public syndrome/evaluator, 36 for locator,
4095 for error vector, 4095 positions in the scan, and at most 35 errors.
The component APIs use immutable tuples and produce new targets; the public
API copies mutable sequence inputs before any stage. The verification is
sequential and local; no partial `FullDecodeResult` is returned from a
failure path.

## 5. Status and exception mapping

| Stage | Actual result/exception | Public status | Cause preservation | Classification | Partial payload |
|---|---|---|---|---|---|
| Input representation is not a non-string `Sequence` | `FullDecodeResult("unsupported_input", syndrome=None, detail=...)` | `unsupported_input` | Detail retained | External representation unsupported | None |
| Input width is not 70 | `FullDecodeResult("invalid_input", syndrome=None, detail=...)` | `invalid_input` | Expected/actual width in detail | Invalid external input | None |
| Field element type/range invalid | `FullDecodeResult("invalid_input", syndrome=None, detail=...)` | `invalid_input` | Validation text retained | Invalid external input | None |
| Zero syndrome / P020 | Validated `ZeroSyndromeTerminal` then `FullDecodeResult("no_error", syndrome=...)` | `no_error` | Terminal is checked; no exception | Promised no-error terminal | No derived payload |
| EEA/controller invariant violation | `EEAInvariantError` (a `RuntimeError`) propagates | No result status | Original class/message visible | Internal invariant failure | No result object |
| P021 zero constant / no supported locator | `NoErrorLocator` | `decoding_failure` | Message retained in `detail`; exception class/traceback is not returned | Typed expected candidate rejection | None |
| P022/P024 evaluator product mismatch | `EvaluatorMismatchError` | `verification_failure` | Message retained in `detail`; exception class/traceback is not returned | Detected cross-stage contract mismatch | None |
| P023 missing/incomplete/repeated root set | `NoErrorLocations` | `decoding_failure` | Message retained in `detail`; exception class/traceback is not returned | Typed expected candidate rejection | None |
| P024 no supported magnitudes / zero denominator or magnitude | `NoErrorMagnitudes` | `decoding_failure` | Message retained in `detail`; exception class/traceback is not returned | Typed expected candidate rejection | None |
| Other malformed internal locator/evaluator/root/magnitude data | Generic `TypeError` or `ValueError` propagates | No result status | Original exception visible | Internal defect or unexpected invalid stage state | No result object |
| Explicitly inconsistent terminal, preserved values, output mapping, or bounds | `_failure("verification_failure", ...)` | `verification_failure` | Specific integrity detail retained | Detected internal contract violation | None |
| Final syndrome computation returns a different tuple | `_failure("verification_failure", ...)` | `verification_failure` | Mismatch detail retained | Verification failure | None |
| Final syndrome computation raises generic exception | Exception propagates, including `TypeError`, `ValueError`, or `RuntimeError` | No result status | Original exception visible | Unexpected runtime/programming failure | No result object |
| All stages and exact syndrome reconstruction succeed | `FullDecodeResult("decoded", ...)` | `decoded` | Complete validated payload returned | Successful verified candidate | Complete payload only after verification |
| `S(z)=z^35` | P018 returns zero remainder; P021 raises `NoErrorLocator`; P025 returns `decoding_failure` | `decoding_failure` | Detail identifies zero constant term | Known off-promise candidate rejection | None |

`FullDecodeStatus` has no dedicated general “valid but outside promised
domain” status. `"unsupported_input"` refers to unsupported external
representation, not arbitrary mathematical non-membership. A typed
candidate rejection is not a membership proof. Generic `TypeError` and
`ValueError` from the internal pipeline are no longer caught, as verified
by P031 fault-injection tests.

## 6. Atomicity, consistency, and preservation findings

- **Input preservation:** `_validate_syndrome` constructs a tuple. Tests
  pass mutable lists and assert they remain unchanged, including expected
  failures and injected exceptions.
- **Stage input preservation:** P021, P022, and P024 return the expected
  preserved values; P025 compares these with original stage inputs before
  proceeding.
- **Coefficient order:** the field and all polynomial stages use
  low-degree-first tuples. Syndrome index `i` is the coefficient of `z^i`.
  Locator factors, evaluator convolution, root evaluation, and derivative
  magnitude evaluation follow that convention.
- **Capacity:** P025 requires 70 input coefficients, uses 36 locator and
  70 evaluator slots, rejects more than 35 locations, and builds exactly
  4095 error symbols.
- **No partial root/magnitude values:** P023/P024 build local collections
  and return only complete result dataclasses; typed failures raise before
  a result is returned.
- **No partial decoder result:** `_failure` returns only status, syndrome,
  and detail. Derived fields stay `None`. Internal exceptions escape before
  a result exists. The final result is constructed after final syndrome
  equality.
- **Zero distinction:** zero syndrome takes the P020 terminal route and
  does not invoke P021–P024. A nonzero syndrome with a constant locator or
  failed roots is not reclassified as no error.
- **Consistency check:** successful candidates are checked with
  `compute_dqi_syndrome`. Tests independently reconstruct expected
  syndromes on their vectors as a separate oracle.

These are classical Python tuple/data-flow properties, not gate-level
uncomputation or quantum atomicity.

## 7. P031 regression audit

The complete current DQI suite includes P031's explicit regression tests.
The following behaviors were verified:

1. **Generic `TypeError`:** injected at P021, P022, and final syndrome
   reconstruction; it propagates.
2. **Generic `ValueError`:** injected at those same internal boundaries;
   it propagates.
3. **Evaluator mismatch:** a corrupted evaluator is detected by
   `EvaluatorMismatchError` and yields `verification_failure` without
   partial output.
4. **Internal invariant failure:** injected `EEAInvariantError` at EEA and
   locator boundaries propagates.
5. **Zero syndrome:** P020 terminal returns `no_error`, no derived payload.
6. **`S(z)=z^35`:** exact 70-slot input returns `decoding_failure` with
   no partial payload and a zero-constant-locator detail.
7. **Supported decoding:** independent sparse patterns through weight 35
   return `decoded` with exact syndrome reconstruction.
8. **Failure atomicity:** injected domain failures, malformed returned
   mappings, and reconstruction mismatch return no derived payload;
   unexpected exceptions produce no result object. Mutable source lists
   remain unchanged.

The generated patterns in `test_p027_assurance_gap_closure.py` inject
additional `RuntimeError` failures at P020, P021, P022, P023, P024, and
final syndrome recomputation; these remain visible.

## 8. Independent end-to-end validation

### 8.1 Oracle method and test cases

`test_p026_independent_audit.py` and
`test_p027_assurance_gap_closure.py` implement test-local GF(2^12)
carryless multiplication and polynomial reduction using `0x1053`,
independent exponentiation, direct syndrome summation, polynomial
convolution/factor products, Horner evaluation, characteristic-two formal
derivatives, root enumeration, and independent magnitude quotients.
Expected values are not computed by calling the production decoder,
production syndrome builder, locator, evaluator, root, or magnitude
functions.

The P026 test
`test_zero_through_maximum_weight_against_independent_pipeline` checks
weights `0, 1, 2, 5, 34, 35` and compares the nonzero cases' expected
locator, evaluator, root positions, magnitudes, error vector, and
independently reconstructed syndrome. The zero case checks the separate
no-error outcome and absence of locator/evaluator outputs.

P027 adds 12 reproducible GF(2^12) vectors: two deterministic seeds at each
weight `1, 2, 5, 20, 34, 35`. It independently compares the same
intermediate and final values. Its reduced GF(8) test exhausts 1,079
patterns for a seven-coordinate/four-syndrome model; this does not imply
exhaustive production-field correctness.

Test suites also include position 0, interior positions, position 4094,
adjacent and widely separated supports; arbitrary tuples; malformed input;
`S(z)=z^35`; typed evaluator/root/magnitude failures; corrupted returned
data; syndrome reconstruction mismatch; and injected invariant/runtime
faults.

### 8.2 Test classification and limits

- **Exhaustive reduced-field:** P027's 1,079 reduced-model patterns and
  its finite field arithmetic checks, only within the stated reduced
  model.
- **Deterministic GF(2^12) samples:** P026/P027 sparse patterns and
  stage-fault inputs, including weights 0, 1, 2, 34, 35.
- **Hand-constructed adversarial cases:** `S(z)=z^35`, malformed values,
  evaluator mismatch, incomplete roots, malformed magnitude mappings,
  and injected exceptions.
- **Not exhaustive:** all GF(2^12) operand pairs, all 70-symbol syndrome
  tuples, all 4095-position error patterns, or all weight-at-most-35
  production inputs.
- **Shared assumptions:** oracles intentionally use the documented
  modulus, alpha, syndrome exponent origin, polynomial basis, and
  low-degree-first coefficient convention. Their computations are
  independent; those assumptions are not independently re-derived for
  every test vector.

## 9. Exact validation command and results

The complete DQI package was run with the following counting runner:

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
start = time.perf_counter()
result = unittest.TextTestRunner(verbosity=1, resultclass=CountingResult).run(suite)
print(f'P032 complete DQI suite: tests={result.testsRun}, subtests={result.subtests_run}, failures={len(result.failures)}, errors={len(result.errors)}, skipped={len(result.skipped)}, runtime={time.perf_counter()-start:.3f}s')
sys.exit(not result.wasSuccessful())
PY
```

**Observed:** 187 tests, 5,702 `addSubTest` callbacks, 0 failures,
0 errors, 0 skipped; 131.546 seconds. The command exited successfully.
This included P020–P031 tests and the independent P026/P027 test modules.
No separate syntax or static analysis command was run because P032 changed
documentation only. `git diff --check` and an explicit report whitespace
check were performed.

## 10. Assurance classification

| Area | Classification | Evidence and limit |
|---|---|---|
| Field arithmetic | **PROVEN** mathematically; **TEST-SUPPORTED** implementation | P028 field derivation and P026 selected arithmetic/full alpha cycle; production loop not formally refined for all pairs. |
| Syndrome construction | **PROVEN** mathematical Horner identity; **TEST-SUPPORTED** implementation | Source matches formula; independent finite sparse vectors. |
| EEA theorem within P029 promised domain | **PROVEN** as a hand derivation, conditional on stated code/field assumptions | P029 proves final `t1` relation for promised nonzero errors; not proof-assistant verified. |
| EEA implementation correspondence | **PARTIAL** | Source and invariants align; selected independent tests; no formal source-refinement proof or full domain exhaustion. |
| Locator construction/normalization | **PROVEN** convention; **TEST-SUPPORTED** implementation | Final `t1` scaling and independent factor-product comparisons; sampled GF(2^12). |
| Evaluator construction | **PROVEN** polynomial identity; **TEST-SUPPORTED** implementation | P022 convolution/truncation and independent boundary/vector tests. |
| Root evaluation | **PROVEN** position convention conditional on locator factorization; **TEST-SUPPORTED** implementation | Full 4095-point loop and independent tested roots; no exhaustive arbitrary locator proof in code tests. |
| Magnitude computation | **PROVEN** formula conditional on P024 mathematical contract; **TEST-SUPPORTED** implementation | Derivative ratio and independent selected values; zero/invalid cases tested. |
| Syndrome reconstruction | **PROVEN** as a control-flow gate for ordinary return; **TEST-SUPPORTED** arithmetic | Mismatch blocks `"decoded"`; independent finite reconstruction checks. |
| P031 exception boundary | **TEST-SUPPORTED** | Typed failures, generic TypeError/ValueError, invariant/runtime injection covered by current suite. |
| Public status consistency | **TEST-SUPPORTED** | Invalid, unsupported, no-error, decode, typed failure, verification mismatch, and propagation paths exercised. |
| Atomicity / partial-result prevention | **TEST-SUPPORTED** | No payload asserted on result failures; exceptions return no result; immutable tuples and list preservation tested. |
| Supported-domain end-to-end behavior | **PARTIAL** | Independent selected vectors through weight 35; no full GF(2^12) domain proof/exhaustion. |
| Arbitrary nonzero syndrome behavior | **PARTIAL** | Some inputs yield bounded verified candidates; others fail. No general membership classification is promised. |
| Production-field correctness | **TEST-SUPPORTED** | Deterministic production vectors and field-cycle checks; not exhaustive over all operands or patterns. |
| Reversible quantum circuit implementation | **BLOCKED** | No complete composed circuit or verifier mapping inspected. |
| Gate-level reversibility proof | **BLOCKED** | Classical register models do not establish gate-level injectivity/cleanup. |
| Official verifier compatibility | **BLOCKED** | No official verifier evidence or executable fixture in this audit. |

The decoder is not classified as `PROVEN` as a whole. P025's overall
assurance remains **PARTIAL**.

## 11. Reproduced defects and corrections

No new integration defect was reproduced during P032; no source or test
change was justified. The P031-specific boundaries passed in the full
suite. The deliberate corrupted-evaluator test is correctly a
`verification_failure`, not an ordinary domain rejection. When a typed
expected failure is converted to a result, its message is copied into
`detail`; its exception class and traceback are not exposed by the public
result. Unexpected exceptions retain their original class and traceback
through propagation.

The P031 source correction remains narrow:

- `NoErrorLocator` denotes the known no-locator candidate outcome.
- `EvaluatorMismatchError` denotes the specific P022/P024 mismatch.
- P025 catches those and the existing `NoErrorLocations`/
  `NoErrorMagnitudes`; it does not catch arbitrary built-in exceptions.
- Final syndrome mismatch remains a structured verification result, while
  an exception thrown by the reconstruction routine propagates.

No historical report was modified.

## 12. Remaining limitations and evidence gaps

1. No general decision procedure certifies whether an arbitrary input tuple
   lies in the P008 promised set. `"decoding_failure"` is not a
   non-membership certificate.
2. The EEA-to-locator mathematical proof is hand-derived; the Python
   implementation has not received a machine-checked refinement proof.
3. Production-field tests are deterministic samples, not exhaustive
   GF(2^12) syndrome or error-pattern coverage.
4. The source syndrome reconstruction uses the production syndrome
   routine; independent test oracles mitigate but do not remove the need
   for full implementation assurance.
5. Any unforeseen internal behavior may still be represented as an
   explicitly detected `verification_failure` if it violates a checked
   result contract; generic exceptions instead propagate. These are
   intentional, distinct failure modes.
6. Error status semantics are for this classical API and are not an
   off-promise total-operation contract for a quantum circuit.
7. No quantum circuit, gate-level workspace proof, official verifier
   compatibility, hardware execution, or P008 readiness was demonstrated.

## 13. Overall P025/full-decoder conclusion

**P025/full-decoder assurance: PARTIAL.** The current source and the
complete passing test suite support the stated bounded classical behavior
for tested vectors and typed failure contracts. The P029 theorem is
conditional on promised nonzero error-generated syndromes; its scope must
not be extended to every tuple accepted by the controller. Successful
decoding verifies a bounded candidate against the syndrome, not an unknown
source error's original weight.

## 14. Recommended P033 scope

P033 should address one evidence gap at a time: develop a source-level
refinement argument or independently checkable proof for the complete
P018-to-P025 pipeline on the promised set, with the P008 domain explicitly
stated. If implementation changes are proposed, require reproducible
counterexamples and retain the P031 typed exception boundary. Do not
reframe arbitrary-syndrome rejection as a universal guarantee; any future
circuit work must separately define its total off-promise operation and
verifier encoding.

## 15. Final validation and stop

| Check | Result |
|---|---|
| Complete DQI suite | 187 tests, 5,702 subtests, 0 failures/errors/skips; 131.546 s |
| `git diff --check` | Passed |
| New report trailing whitespace | None |
| Branch / HEAD before | `feat/dqi-decoder` / `a93ba81850d9a017297f65d254527732b0112fa3` |
| Branch / HEAD after | `feat/dqi-decoder` / `a93ba81850d9a017297f65d254527732b0112fa3` |
| Staging/commit | No staged changes; no commit created |
| Modified/deleted existing files | None / none |
| New file | `docs/research/DQI_P032_DECODER_CONTRACT_INTEGRATION_AUDIT.md` |

All pre-existing tracked and untracked work was preserved. P032 is complete;
P025 assurance remains PARTIAL. No P033 work was started.
