# DQI-P027 — Decoder Assurance Gap Closure and Expanded Adversarial Verification

## 1. Executive summary

P027 expands the independent evidence around the bounded classical DQI
decoder and makes a narrow exception-contract correction.

- Exhaustively audited the finite GF(8) field table (64 operand pairs) and
  all 1,079 error patterns of weight at most two for a seven-coordinate,
  four-syndrome reduced model. Each pattern's syndrome, locator, evaluator,
  inverse roots, derivative magnitudes, and reconstructed syndrome were
  checked using test-local arithmetic.
- Independently checked 12 reproducible GF(2^12) decoder vectors: two each
  at weights 1, 2, 5, 20, 34, and 35. Every vector matched independently
  computed syndrome, locator, evaluator, roots, magnitudes, error vector,
  and syndrome reconstruction.
- Tested deterministic patterns of weights 36, 37, and 40. All three were
  rejected by the current decoder with an incomplete-root `decoding_failure`;
  this is sample evidence only.
- Confirmed that universal rejection of weight-36-origin syndromes is not
  a valid syndrome-only contract. Given the stated DQI minimum distance 71,
  a weight-71 codeword can be partitioned into disjoint supports of sizes
  36 and 35. The corresponding weight-36 and weight-35 patterns have the
  same syndrome. Therefore, a correct syndrome decoder may accept some
  syndromes produced by a weight-36 pattern when a supported weight-35
  explanation exists.
- Updated `decode_syndrome` so its typed internal `EEAInvariantError` is
  not mislabeled as an ordinary decoding failure. Expected domain
  rejections remain status results; invariant/programming/runtime defects
  stay visible as exceptions.

**P025 assurance recommendation: PARTIAL.** The expanded evidence strongly
supports the classical mathematical pipeline on tested vectors and the
exhaustive reduced model, but does not exhaust the GF(2^12) bounded domain
or prove the implementation correct for every valid syndrome. P025's
historical report was not changed.

P027 does not establish a quantum circuit, gate-level reversibility, a
reversible full-decoder implementation, official verifier compatibility,
hardware execution, or P008 readiness.

## 2. Scope, baseline, and worktree

This phase inspected the live P008 specification, P020–P026 reports,
P020–P025 implementation modules, corresponding tests, the P026
independent-oracle tests, public result/status contracts, and the actual
working-tree state. No INVSQRT code was run.

| Item | At start | At completion |
|---|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` | Same |
| Branch | `feat/dqi-decoder` | `feat/dqi-decoder` |
| HEAD | `a93ba81850d9a017297f65d254527732b0112fa3` | Same |
| Staged changes | None | None |
| Pre-existing tracked changes | `src/dqi_decoder/iterative_eea.py`, `tests/dqi_decoder/test_iterative_eea.py` | Preserved |
| Pre-existing untracked paths | P020–P026 reports and code/tests, Python caches, `src/invsqrt_opt/` | Preserved |

Created:

- `tests/dqi_decoder/test_p027_assurance_gap_closure.py`
- `docs/research/DQI_P027_ASSURANCE_GAP_CLOSURE_REPORT.md`

Modified:

- `src/dqi_decoder/full_decoder.py` — stopped catching
  `EEAInvariantError` as an ordinary `decoding_failure`.

No P020–P025 mathematical convention or implementation module other than
the public P025 exception boundary was changed. No earlier report, README,
unrelated file, dependency, or INVSQRT artifact was modified. Nothing was
staged, committed, pushed, merged, cherry-picked, reset, cleaned, or
deleted.

## 3. P026 finding-to-remediation matrix

| P026 gap | P027 action | Result / remaining boundary |
|---|---|---|
| GAP-027-01: incomplete legal-domain coverage | Added exhaustive GF(8) algebra/pattern checks and 12 deterministic GF(2^12) end-to-end vectors across low, intermediate, and boundary correction weights. | Stronger finite evidence. Exhaustive GF(2^12) syndromes and all weight-≤35 patterns remain infeasible and unclaimed. |
| GAP-027-02: weight-36 rejection assurance | Analyzed the syndrome equivalence relation using the stated minimum distance; tested weights 36, 37, 40 with reproducible vectors. | Universal rejection is unsound for a syndrome-only decoder. The three selected vectors reject, but that cannot be generalized to all such vectors. |
| GAP-027-03: unexpected exception behavior | Classified the existing status/exception boundary and changed one concrete misclassification: internal `EEAInvariantError` now propagates. Added fault injection for typed mathematical failures, reconstruction, verification, invariant failures, and generic runtime faults. | Expected mathematical/input errors stay structured; internal invariant and unexpected runtime faults remain visible. Arbitrary exceptions are not swallowed. |
| GAP-027-04: overall assurance status | Defined evidence criteria below and reassessed P025. | P025 remains PARTIAL overall; no reproduced decoder defect. Historical P025 report remains untouched. |

## 4. Assurance criteria

These labels describe evidence for the stated scope; they are not claims of
quantum or official-verifier readiness.

| Label | P027 criterion |
|---|---|
| PASS | The exact bounded claim is supported by the relevant mathematical contract and either exhaustive testing of that entire claim domain or an independent proof adequate to cover it; no reproducible contradiction is known. |
| PARTIAL | Evidence supports the tested subset, but material portions of the declared domain or required independent evidence remain unverified. |
| FAIL | A reproducible violation of an established mathematical or implementation contract exists. |
| BLOCKED | Required primary contract evidence, artifacts, authorization, or test capability is absent, preventing a reliable conclusion. |

The P025 classical implementation is **PARTIAL** under this rubric. Its
tested cases pass, but its entire 70-element syndrome domain and every
promised error pattern have not been exhausted or formally proved against
the live implementation.

## 5. Exception-contract analysis and remediation

### Public result semantics

`decode_syndrome` returns `FullDecodeResult` with statuses
`no_error`, `decoded`, `invalid_input`, `unsupported_input`,
`decoding_failure`, and `verification_failure`.

- Top-level type/shape/value validation returns `unsupported_input` or
  `invalid_input`; it does not raise for those expected inputs.
- P023 `NoErrorLocations`, P024 `NoErrorMagnitudes`, and stage
  `TypeError`/`ValueError` rejections are mapped to `decoding_failure`.
- Invalid reconstructed error data (`TypeError`/`ValueError`) and a
  reconstructed-syndrome mismatch map to `verification_failure`.
- P020 `ZeroSyndromeTerminal` produces `no_error` only after terminal
  consistency checks.
- `EEAInvariantError` denotes a broken EEA/controller invariant, not an
  ordinary “no candidate” mathematical outcome. It is not caught after
  P027 and now propagates.
- Other runtime/programming exceptions (including scratch-cleanup
  `RuntimeError`) continue to propagate. No `except Exception` or blanket
  `except RuntimeError` was added.

### Concrete production correction

Before P027, `full_decoder.py` caught `EEAInvariantError` together with
expected candidate rejections and returned `status="decoding_failure"`.
That could conceal an internal controller invariant defect as a normal
mathematical rejection. P027 removes only `EEAInvariantError` from that
catch tuple. The exception is imported no longer by the integration module.

Compatibility implication: callers that relied on invariant violations
being returned as `decoding_failure` will now see `EEAInvariantError`.
This is intentional fail-visible behavior for an internal defect. Expected
no-root/no-magnitude and ordinary typed input/domain rejections retain their
existing status behavior. P020–P025 arithmetic, conventions, and data
contracts remain unchanged.

## 6. Independent oracle architecture

The new P027 test module calculates expected values without invoking
production helpers for arithmetic, syndrome generation, locator/evaluator
construction, root evaluation, or magnitude recovery.

### Production-field oracle

- Carryless multiplication followed by independent polynomial long
  reduction modulo `0x1053`.
- Independent repeated-squaring powers, inverse via exponent `4094`,
  low-degree-first polynomial convolution and Horner evaluation.
- Direct syndrome summation over sparse position/magnitude pairs.
- Locator factor product `(1, alpha^j)` in characteristic two.
- Evaluator formed by independent `S * Lambda` convolution, retaining only
  coefficients 0–69.
- Root scan at `alpha^(-j)` for `j=0..4094`.
- Formal derivative with coefficient `lambda_k` placed at degree `k-1`
  only for odd `k`; direct derivative evaluation and field division.
- Error-vector creation and direct reconstruction of all 70 syndrome
  coefficients.

The shared mathematical assumptions are the DQI equations recorded by
P008: polynomial-basis GF(2^12) modulo `0x1053`, `alpha=2`,
`s_i=sum_j e_j alpha^((i+1)j)`, locator factors
`(1-alpha^j z)`, and `Omega=(S Lambda) mod z^70`. They are independently
cross-checked against the P008/P006/P007 recorded equations and the existing
test-local arithmetic, but remain mathematical-source assumptions rather
than official wire-format evidence.

### Reduced-field oracle

A separate test-local GF(8) arithmetic model uses irreducible polynomial
`x^3+x+1` (`0b1011`), primitive element 2, seven nonzero positions, four
syndrome coefficients, and correction radius two. It exhausts all 64
ordered field multiplication pairs, all seven nonzero inverses, and all
error patterns of weight 0, 1, or 2:

```text
1 + 7*7 + C(7,2)*7^2 = 1,079 patterns
```

For every pattern, it independently calculates syndrome, locator,
evaluator modulo `z^4`, all inverse roots, formal derivative magnitudes,
and reconstructed syndrome. It also checks that no two distinct patterns
of weight at most two collide in the four-symbol syndrome; all 1,079
syndromes are distinct.

The preserved properties are field arithmetic in characteristic two,
primitive-element position enumeration, consecutive syndrome powers,
locator reciprocal roots, key-equation truncation, formal differentiation,
and the magnitude-ratio identity. The reduced test does **not** infer
GF(2^12)-specific irreducibility, 4095-position behavior, DQI's 70/35
capacity, the P018 EEA schedule/capacities, or correctness of the production
decoder implementation on all inputs.

## 7. Production-field deterministic coverage

Exactly 12 independent GF(2^12) end-to-end vectors are generated: two
seeds for each weight `(1, 2, 5, 20, 34, 35)`.

For seed 0 the position prefix is `(0, 1, 4094, 2047)`; for seed 1 it is
`(4094, 4093, 0, 2048)`. Prefixes are truncated to the requested weight.
Further positions are generated from `candidate=73 + seed*1013`, repeatedly
using `(candidate*137 + 29) mod 4095`, skipping duplicates, and incrementing
candidate. At position index `q` within the generated tuple, the nonzero
magnitude is:

```text
(((position*0x129) XOR (seed*0x35B) XOR ((q+1)*0x7D) XOR 0xA53)
  AND 0xFFF), replacing zero by one.
```

Every vector checks exact status, syndrome, 36-slot locator, 70-slot
evaluator, ascending roots, position-magnitude mapping, 4095-slot error
vector, independent magnitude formula, and independent syndrome
reconstruction. The list includes both endpoint positions, adjacent
positions, widely separated positions, varied magnitudes, intermediate
weight 20, and weights 34 and 35.

These are deterministic samples, not exhaustive GF(2^12) tests. No
randomized testing was run.

## 8. Beyond-capacity analysis

P008 states the DQI code has minimum distance `d=71` and promised decoding
radius 35. If a weight-71 codeword `c` exists, partition its support into
sets of 36 and 35 coordinates. Let `e36` equal `c` on the first set and
zero elsewhere; let `e35` equal `c` on the other set and zero elsewhere.
Then `e36 + e35 = c` in characteristic two, so `B^T e36 = B^T e35`.
Thus at least one syndrome generated by a weight-36 pattern has a valid
weight-35 explanation. Since the specification states the minimum distance
is exactly 71, this possibility is part of the mathematical code contract,
not an implementation failure.

The decoder receives only the syndrome. It cannot soundly reject solely
because an unknown source pattern had weight 36. It should return a
supported-domain explanation when it successfully finds and verifies one;
failure to find a candidate does not prove that no such explanation exists.
P027 does not manufacture a particular weight-71 codeword witness, nor
does it claim all weight-36 syndromes are ambiguous.

Three deterministic beyond-capacity patterns were separately generated
with seed 0 using the production generator above:

| Source pattern weight | Observed status | Detail |
|---:|---|---|
| 36 | `decoding_failure` | Locator did not have a complete distinct root set |
| 37 | `decoding_failure` | Locator did not have a complete distinct root set |
| 40 | `decoding_failure` | Locator did not have a complete distinct root set |

For any future beyond-capacity case accepted as `decoded`, the test requires
an output of weight at most 35 that independently reconstructs the exact
same syndrome. That is a valid alternate supported explanation and is not
counted as an incorrect acceptance. For rejected samples, no conclusion is
drawn that the syndrome is mathematically undecodable.

## 9. Fault-injection results

The fault tests cover the P020 EEA stage, P021 locator stage, P022 evaluator
stage, P023 root stage, P024 magnitude stage, reconstruction validation,
and final syndrome verification.

| Injected condition | Expected contract | Observed |
|---|---|---|
| Top-level wrong width, invalid field element, unsupported iterator | Structured input status; no derived payload | PASS |
| P021/P022 `ValueError`, P023 `NoErrorLocations`, P024 `NoErrorMagnitudes` | `decoding_failure`; no partial payload | PASS |
| Reconstruction `ValueError` or malformed/out-of-range mapping | `verification_failure`; no partial payload | PASS |
| Final reconstructed syndrome mismatch | `verification_failure`; no partial payload | PASS |
| P020/P021 `EEAInvariantError` | Propagate as internal invariant defect; no result object | PASS after P027 production correction |
| `RuntimeError` injected at P020–P024 or final syndrome computation | Propagate visibly; do not convert to a success/status fallback | PASS |
| Mutable list input during expected failure | Original list remains unchanged | PASS |

The API constructs derived payload only after successful stages and final
syndrome verification. A propagating exception returns no `FullDecodeResult`.

## 10. Finding disposition and remaining limitations

- No reproducible mathematical error was found in the tested P025 chain.
- GAP-027-01 is mitigated by exhaustive small-field evidence and 12
  independently checked production-field vectors; full production-domain
  proof/exhaustion remains unavailable.
- GAP-027-02 is resolved as a contract question: universal rejection of
  weight-36-origin syndromes is not guaranteed and must not be implemented.
- GAP-027-03 is improved by letting EEA invariant defects propagate.
  Existing `TypeError`/`ValueError` component rejections remain mapped to
  statuses; as with the existing component APIs, a defect expressed using
  one of those built-in types can be indistinguishable from a domain
  rejection. No blanket catch was added.
- GAP-027-04 is addressed by explicit criteria; overall P025 assurance
  remains PARTIAL.

## 11. Validation

All final test runs passed with zero failures, errors, or skips.

| Scope | Command | Result |
|---|---|---|
| P027 focused | Counting discovery runner below | 8 tests, 28 subtests, 0 failures, 0 errors, 0 skipped; 33.432 s |
| P005–P026 regression | Selector runner below | 177 tests, 5,670 subtests, 0 failures, 0 errors, 0 skipped; 107.589 s |
| Complete DQI package | Discovery runner below | 185 tests, 5,698 subtests, 0 failures, 0 errors, 0 skipped; 140.303 s |

All commands below count `addSubTest` calls with a
`unittest.TextTestResult` subclass and report failures, errors, skips, and
elapsed time.

P027 focused command:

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
    'tests/dqi_decoder', pattern='test_p027_assurance_gap_closure.py'
)
started = time.perf_counter()
result = unittest.TextTestRunner(
    stream=sys.stdout, verbosity=1, resultclass=CountingResult
).run(suite)
elapsed = time.perf_counter() - started
print(
    f'P027 focused: tests={result.testsRun}, '
    f'subtests={result.subtests_run}, failures={len(result.failures)}, '
    f'errors={len(result.errors)}, skipped={len(result.skipped)}, '
    f'runtime={elapsed:.3f}s'
)
sys.exit(not result.wasSuccessful())
PY
```

P005–P026 regression command:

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
    'test_full_decoder', 'test_p026_independent_audit', 'test_field',
    'test_polynomial', 'test_syndrome', 'test_decoder',
)
suite = unittest.defaultTestLoader.loadTestsFromNames(selectors, module=None)
started = time.perf_counter()
result = unittest.TextTestRunner(
    stream=sys.stdout, verbosity=1, resultclass=CountingResult
).run(suite)
elapsed = time.perf_counter() - started
print(
    f'P005-P026 regression: tests={result.testsRun}, '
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
PYTHONPYCACHEPREFIX=/tmp/p027-pycache python -m py_compile \
  src/dqi_decoder/full_decoder.py \
  tests/dqi_decoder/test_p027_assurance_gap_closure.py
```

`git diff --check` and trailing-whitespace checks were also run; exact final
results are recorded after the final validation run.

## 12. P025 assurance and next dependencies

**Updated P025 overall assurance: PARTIAL.** Confidence is improved for the
tested classical domain but not promoted to PASS because the entire
GF(2^12) syndrome domain and every weight-≤35 error pattern have not been
formally proved against the implementation or exhaustively tested.

Recommended next dependencies, without beginning P028:

1. If stronger universal assurance is required, provide a formal proof or
   exhaustive/property-based argument connecting the exact P018 EEA
   stopping rule and locator/evaluator/magnitude outputs to every
   weight-≤35 syndrome.
2. Obtain an explicit weight-71 codeword witness or independently verified
   code construction if a concrete weight-36/weight-35 syndrome-collision
   fixture is desired; this is not needed to reject a blanket
   weight-36-rejection rule under the stated minimum-distance contract.
3. Keep all future decoder consumers aware that expected status outcomes
   and propagated internal exceptions are distinct.
4. Treat verifier mapping, phase handling, circuit reversibility, official
   compatibility, hardware execution, and P008 readiness as separate
   blocked work, not consequences of these classical tests.

P027 stops here. It does not start P028.
