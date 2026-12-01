# DQI-P031 — Decoder Failure Taxonomy and Exception-Boundary Audit

## 1. Executive summary

P031 audited the current DQI decoder's external-input validation, zero
syndrome terminal, EEA-to-locator rejection, stage failures, invariant
checks, exception propagation, and success verification.

The P030 concern was confirmed: the P025 integration caught generic
`TypeError` and `ValueError` from internal stages and returned
`decoding_failure`. Those built-in exceptions also describe malformed
internal state or programming defects, so they could not reliably separate
ordinary unsupported-domain outcomes from implementation defects.

The boundary is now narrow and explicit:

- External representation, width, and field-element errors retain the
  existing `unsupported_input` and `invalid_input` results.
- P020 zero syndrome remains a separate validated `no_error` terminal.
- A P021 result with no supported locator raises the new
  `NoErrorLocator(ValueError)`; P023/P024's existing typed expected
  rejections remain `NoErrorLocations` and `NoErrorMagnitudes`. Only these
  typed domain failures map to `decoding_failure`.
- A P024 evaluator/product inconsistency raises
  `EvaluatorMismatchError(ValueError)` and maps specifically to
  `verification_failure`.
- Other `TypeError`/`ValueError` raised inside the decoding pipeline,
  including final syndrome reconstruction, now propagate. EEA invariant
  errors and unexpected runtime/programming exceptions also remain
  visible.
- Explicitly detected component-contract violations and final syndrome
  mismatches still return `verification_failure`, with no partial decode
  payload.

The known off-promise input `S(z)=z^35` still returns
`decoding_failure` without partial output: the EEA reaches zero remainder,
P021 rejects final `t1=z^35` for its zero constant term, and that rejection
uses the typed `NoErrorLocator` boundary. The decoder does not claim that
every valid 70-coefficient syndrome outside the promised set can be
identified as such. `decoding_failure` means the pipeline could not produce
a supported candidate; it is not a proof of mathematical non-membership.

No mathematical domain or public result status was changed. P025's overall
assurance remains **PARTIAL**. P031 does not establish a quantum circuit,
gate-level reversibility, official verifier compatibility, hardware
execution, or P008 readiness.

## 2. Scope and repository state

The audit read the current P008 specification and P020–P030 reports,
inspected the live decoder/stage implementations and their exception
classes, and reproduced the relevant test contracts. The P022 report used
was the repository copy, as requested. No INVSQRT code was run or changed.

| Item | At start | At completion |
|---|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` | Same |
| Branch | `feat/dqi-decoder` | `feat/dqi-decoder` |
| HEAD | `a93ba81850d9a017297f65d254527732b0112fa3` | Same |
| Staged changes | None | None |
| Pre-existing tracked changes | `src/dqi_decoder/iterative_eea.py`, `tests/dqi_decoder/test_iterative_eea.py` | Preserved |
| Pre-existing untracked work | P020–P030 reports, P020–P027 modules/tests, caches, `src/invsqrt_opt/`, and other existing DQI artifacts | Preserved |

Created:

- `docs/research/DQI_P031_FAILURE_TAXONOMY_AND_EXCEPTION_BOUNDARY_AUDIT.md`

Modified:

- `src/dqi_decoder/full_decoder.py`
- `src/dqi_decoder/locator_polynomial.py`
- `src/dqi_decoder/error_magnitudes.py`
- `tests/dqi_decoder/test_full_decoder.py`
- `tests/dqi_decoder/test_locator_polynomial.py`
- `tests/dqi_decoder/test_p027_assurance_gap_closure.py`

Deleted:

- None.

No earlier report, branch, commit, staged path, dependency, README, or
unrelated file was changed. The six modified source/test files were already
untracked work in the initial worktree; they remain untracked and their
P020–P027 content was preserved apart from the P031 edits listed above.

## 3. Evidence inspected

### Research reports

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

P008 §3.1 defines the promised syndrome set and uniqueness claim; its
off-promise contract is not a total syndrome-membership result. P020
separates zero syndrome from EEA processing. P021 documents the zero
constant-term locator rejection. P023 and P024 define typed no-root and
no-magnitude failures. P025 specifies no partial payload and verified
syndrome reconstruction. P026/P027 cover fault injection and
exception-propagation history. P028 theorem 028-08 describes the success
verification path. P029/P030 restrict the locator theorem to
error-generated syndromes of weight at most 35 and analyze `S(z)=z^35`.

### Source and tests

- Source: `full_decoder.py`, `locator_polynomial.py`,
  `error_magnitudes.py`, `error_locations.py`, `error_evaluator.py`,
  `iterative_eea.py`, `syndrome.py`, and `field.py`.
- Tests: `test_full_decoder.py`, `test_locator_polynomial.py`,
  `test_iterative_eea.py`, `test_error_evaluator.py`,
  `test_error_locations.py`, `test_error_magnitudes.py`,
  `test_p026_independent_audit.py`, and
  `test_p027_assurance_gap_closure.py`.

Current code anchors after P031:

- External validation: `src/dqi_decoder/full_decoder.py:70-89`.
- Narrow stage catches and final reconstruction: `full_decoder.py:212-218`.
- `NoErrorLocator`: `src/dqi_decoder/locator_polynomial.py:31`,
  raised for zero terminal at line 49 and zero constant term at line 137.
- `EvaluatorMismatchError`: `src/dqi_decoder/error_magnitudes.py:37`,
  raised for evaluator/product mismatch at line 151.
- Regression and injection coverage:
  `tests/dqi_decoder/test_p027_assurance_gap_closure.py:435-545`,
  `tests/dqi_decoder/test_full_decoder.py:227-253`, and
  `tests/dqi_decoder/test_locator_polynomial.py:286-294`.

## 4. Failure taxonomy

| Category | Meaning and detection | Public behavior | Partial payload |
|---|---|---|---|
| Invalid external input | Supported representation, but wrong sequence width or a field element has an invalid type/range | `invalid_input`; validation details retained | None |
| Unsupported external representation | Not a non-string `Sequence`, e.g. string, bytes, scalar, or iterator | `unsupported_input` | None |
| Valid but unsupported mathematical input | A well-formed syndrome for which the P008 weight-≤35 promise is not established | Not generally decidable by this API. If a known typed stage rejection occurs, it maps to `decoding_failure`; no new status was added | None |
| Expected decoding failure | Typed P021 no-locator, P023 no-complete-root-set, or P024 no-supported-magnitudes signal | `decoding_failure` | None |
| Detected internal contract/invariant mismatch | Explicitly checked mismatch: bad terminal consistency, wrong preserved values, malformed returned mapping, evaluator mismatch, or reconstructed syndrome differs | `verification_failure` | None |
| Internal invariant exception | EEA/controller invariant or a runtime scratch/uncomputation assertion fails | Propagates as the original exception | No result object |
| Unexpected runtime/programming failure | Other exception from an internal stage or final syndrome routine, including generic `TypeError`/`ValueError` | Propagates; not relabeled as mathematical failure | No result object |
| Successful verified decode | All stages return consistent outputs; at most 35 locations; production reconstruction exactly equals input syndrome | `decoded` | Complete result only after verification |
| Promised zero syndrome | Verified P020 terminal, no EEA or downstream stage | `no_error` | All derived payload fields are `None` |

### Mathematical-classification boundary

P008's supported set is `D={B^T e : wt(e)<=35}`. The current API does not
perform an independent general membership test for arbitrary syndromes.
P029's theorem proves the locator relation only for nonzero syndromes
generated by promised errors; it does not extend to every tuple accepted by
P018/P025. A failed stage therefore cannot, by itself, prove that the
syndrome lies outside `D`.

For `S(z)=z^35`, P029/P030 give a specific proof that the tuple is outside
the promised set: its first 35 syndrome coefficients vanish, which would
force every magnitude in any nonzero error pattern of weight at most 35 to
zero by the corresponding Vandermonde system, while the coefficient at
degree 35 is one. That input is an explicit known unsupported case, not a
general recipe for classifying all arbitrary syndromes.

Likewise, an out-of-radius source error can yield a syndrome with an
in-radius explanation. A `decoded` result proves that the returned
candidate is a bounded-weight witness under the implementation's syndrome
function; it does not disclose the unknown source pattern's weight.

## 5. Exception-boundary audit and changes

### Before P031

`decode_syndrome` caught
`(NoErrorLocations, NoErrorMagnitudes, TypeError, ValueError)` around the
P020–P024 chain and mapped all of them to `decoding_failure`. It also
caught `TypeError`/`ValueError` from final `compute_dqi_syndrome` and mapped
them to `verification_failure`. Because the integration supplies
internally-created, already validated stage inputs, generic built-in
exceptions there could indicate defects rather than ordinary caller-input
errors.

P027 had fault injection treating arbitrary `ValueError` from P021/P022
as expected decoding failure and from final syndrome reconstruction as a
verification result. P030 correctly identified this as a classification
limitation. P031 replaces that implicit convention with narrow typed
boundaries.

### Current boundaries

1. `_validate_syndrome` retains its existing `TypeError`/`ValueError`
   classification because it is the explicit external-input validation
   boundary.
2. `NoErrorLocator(ValueError)` is raised only when a P021 operation has no
   supported locator: the explicit P020 terminal passed directly to P021,
   or the final EEA locator coefficient has zero constant term. The subclass
   preserves compatibility for direct callers that catch `ValueError`.
3. `NoErrorLocations` and `NoErrorMagnitudes` remain the P023/P024 typed
   expected candidate failures.
4. `EvaluatorMismatchError(ValueError)` identifies the specific P024
   validation where the evaluator does not equal the P022 product for the
   supplied syndrome and locator. P025 maps this identified
   cross-component mismatch to `verification_failure`; unrelated
   `ValueError` exceptions are not caught.
5. The final syndrome recomputation no longer catches built-in exceptions.
   A returned but unequal syndrome is still the explicit
   `verification_failure` outcome. An exception while recomputing is an
   internal failure and propagates.
6. EEAInvariantError and scratch/runtime errors continue to propagate.
   No blanket `except Exception` or broad `except RuntimeError` exists.
7. Explicit integrity checks already implemented in P025 continue to
   return `verification_failure` when they detect a wrong zero terminal,
   altered inputs, malformed position/magnitude outputs, or a syndrome
   mismatch. They return only a status/detail and no partial decode data.

This keeps `FullDecodeStatus` unchanged. The status distinctions remain
compatible; the behavior change is that previously hidden internal
`TypeError`/`ValueError` failures now surface as exceptions unless they are
one of the explicitly typed outcomes above.

### No-partial-result guarantee

`FullDecodeResult` is constructed with derived payload only after the
reconstruction check. `_failure` constructs only status, syndrome, and
detail. For expected stage failures, explicit verification failures, and
the known `S=z^35` rejection, all of `error_symbols`, `error_positions`,
`position_magnitudes`, `locator_polynomial`, and `evaluator_polynomial`
remain `None`. When an internal exception propagates, no
`FullDecodeResult` is returned at all. The original mutable input list is
copied during validation and is not modified.

## 6. P020 and `S(z)=z^35` contracts

- P020 validates the all-zero 70-tuple as the distinct `no_error`
  terminal. P021–P024 are not called and no locator, evaluator, location,
  magnitude, or error vector is fabricated.
- A nonzero tuple is not treated as the no-error terminal.
- For the exact 70-slot `S(z)=z^35` input, the EEA returns zero remainder
  after one active round and final `t1=z^35`. Its constant coefficient is
  zero; P021 raises `NoErrorLocator`, and P025 returns `decoding_failure`
  with no derived payload.
- This expected result is specific to the established counterexample. No
  universal claim is made that every out-of-promise syndrome will produce
  a typed stage failure or that every weight-greater-than-35 source pattern
  must be rejected.

## 7. Test changes and independent fault injection

The P031 tests establish:

- P021, P023, and P024's explicitly typed expected failures produce
  `decoding_failure` with no partial payload.
- Injected generic `TypeError` and `ValueError` from locator, evaluator,
  and final syndrome stages propagate; source lists remain unchanged.
- `EvaluatorMismatchError` from corrupted evaluator output produces
  `verification_failure`, while arbitrary errors from the same internal
  stage remain visible.
- `S(z)=z^35` returns the expected typed failure path with no partial
  output.
- Existing P020 no-error, EEA invariant propagation, runtime fault
  propagation, malformed output, and final syndrome mismatch tests remain
  active.

The field/syndrome oracle in P027 tests independently generates sparse
syndromes for the test vectors. These are deterministic regression vectors,
not exhaustive GF(2^12) coverage.

## 8. Exact validation results

### Final focused regression and fault-injection command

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
    'test_full_decoder',
    'test_iterative_eea',
    'test_locator_polynomial',
    'test_error_evaluator',
    'test_error_locations',
    'test_error_magnitudes',
    'test_p027_assurance_gap_closure',
)
suite = unittest.defaultTestLoader.loadTestsFromNames(selectors)
start = time.perf_counter()
result = unittest.TextTestRunner(verbosity=1, resultclass=CountingResult).run(suite)
print(f'P031 targeted regression: tests={result.testsRun}, subtests={result.subtests_run}, failures={len(result.failures)}, errors={len(result.errors)}, skipped={len(result.skipped)}, runtime={time.perf_counter()-start:.3f}s')
sys.exit(not result.wasSuccessful())
PY
```

**Final result:** 97 tests, 153 subtests, 0 failures, 0 errors, 0 skipped;
73.948 seconds.

An earlier iteration of the focused runner found one error: the corrupted
evaluator test reached P024's generic `ValueError` but still expected
`decoding_failure`. P031 introduced the narrow `EvaluatorMismatchError`
and classified that explicit cross-stage inconsistency as
`verification_failure`. The corrected rerun passed, and the final targeted
regression above also passed.

### Syntax and whitespace checks

```sh
PYTHONPYCACHEPREFIX=/tmp/p031-pycache python -m py_compile \
  src/dqi_decoder/full_decoder.py \
  src/dqi_decoder/locator_polynomial.py \
  src/dqi_decoder/error_magnitudes.py \
  tests/dqi_decoder/test_full_decoder.py \
  tests/dqi_decoder/test_locator_polynomial.py \
  tests/dqi_decoder/test_p027_assurance_gap_closure.py
```

Result: passed.

```sh
git diff --check
```

Result: passed. A complete DQI suite was not run for P031; the targeted
regression covered the decoder, P020, P021–P024 stages, and P027 assurance
and fault-injection tests.

## 9. Assurance classification and remaining gaps

| Claim | Classification | Reason |
|---|---|---|
| External malformed/unsupported input gets its established status | **PASS for tested contract** | Validation remains isolated at the public boundary; existing tests pass. |
| Zero syndrome remains a separate no-error terminal | **PASS for tested contract** | P020 behavior and iterative EEA regressions pass. |
| Typed no-locator/root/magnitude outcomes map to decoding failure | **PASS for tested contract** | Specific exception types only are caught and tested. |
| Generic internal `TypeError`/`ValueError` is no longer silently classified | **PASS for audited stages** | Injected built-in exceptions propagate at locator, evaluator, and reconstruction boundaries; runtime and invariant propagation regressions pass. |
| Explicit output inconsistencies remain structured and payload-free | **PASS for tested contract** | Evaluator mismatch and reconstruction mismatch return `verification_failure`; tests assert no partial data. |
| All arbitrary syndromes are classified as inside/outside the promised set | **BLOCKED / not claimed** | General membership testing is not part of this bounded decoder contract; stage failure does not prove non-membership. |
| Full source refinement / all-domain correctness | **PARTIAL** | Mathematical theorem is hand-derived; sampled and reduced-field tests do not exhaust the GF(2^12) promised domain. |
| Circuit, gate-level, verifier, or hardware assurance | **BLOCKED / out of scope** | No corresponding artifacts or validation were created. |

The recommended overall decoder assurance remains **PARTIAL**, consistent
with P025–P030. P031 narrows exception classification but does not expand
the mathematical domain or prove universal decoder correctness.

Remaining gaps:

1. The API cannot determine in general whether an arbitrary input syndrome
   is in `D`; a `decoding_failure` must not be interpreted as a
   non-membership certificate.
2. Tests are targeted and sampled, not exhaustive over GF(2^12), all 70
   coefficient syndromes, or every promised error pattern.
3. Some explicit internal inconsistencies intentionally remain result
   statuses (`verification_failure`) rather than raised typed exceptions;
   this preserves the established public result API.
4. No formal source-refinement proof, quantum circuit, gate-level
   reversibility proof, official verifier result, hardware run, or P008
   readiness evidence is supplied.

## 10. Final state and stop

At completion the branch remains `feat/dqi-decoder` and HEAD remains
`a93ba81850d9a017297f65d254527732b0112fa3`. There are no staged changes.
The previously tracked modifications to the iterative EEA and its tests
remain untouched. All prior untracked work remains present; the P031
source/test edits are listed in §2. `git diff --check` passes.

P031 is complete. P025 overall assurance remains **PARTIAL**. No P032 work
was started.
