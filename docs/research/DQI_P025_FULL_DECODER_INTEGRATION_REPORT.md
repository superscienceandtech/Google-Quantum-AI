# DQI-P025 — Bounded Classical Full-Decoder Integration

## 1. Objective and result

**P025 status: PASS for the tested bounded classical syndrome-decoding
pipeline.**

The new `decode_syndrome` entry point composes the existing P020–P024
components in dependency order, reconstructs the full 4095-symbol error
vector, and requires exact syndrome reconstruction before returning
`decoded`. Zero syndrome routes through P020 and returns `no_error` without
creating locator, evaluator, position, magnitude, or error-vector outputs.
Every failure outcome contains a status and explanation but no partial
decode payload.

This PASS applies only to the classical mathematical/register-model API and
the recorded test domain. It is not a quantum decoder, gate-level
reversibility proof, official-verifier result, or P008 readiness claim.

## 2. Baseline and change control

| Item | Before work | At completion |
|---|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` | Same |
| Branch | `feat/dqi-decoder` | `feat/dqi-decoder` |
| HEAD | `a93ba81850d9a017297f65d254527732b0112fa3` | Same |
| Staged paths | None | None |
| Existing tracked changes | `src/dqi_decoder/iterative_eea.py`, `tests/dqi_decoder/test_iterative_eea.py` | Preserved |
| README SHA-256 | `6fc9e83d0fb74d8f163fbd1c0fb0d0da246bd33e218e86ee56bd78ec15379027` | Same |

Created:

- `src/dqi_decoder/full_decoder.py`
- `tests/dqi_decoder/test_full_decoder.py`
- `docs/research/DQI_P025_FULL_DECODER_INTEGRATION_REPORT.md`

Modified:

- None. The new API is imported from `dqi_decoder.full_decoder`; the package
  initializer was not changed.

No P020–P024 source, test, or report was changed. Existing P020–P024
artifacts, Python caches, `src/invsqrt_opt/`, README contents, and the two
pre-existing tracked modifications were preserved. No dependency or quantum
SDK was added. Nothing was staged, committed, pushed, deleted, cleaned, or
overwritten; no branch or Git-history operation occurred.

## 3. Evidence inspected

### Specifications and reports

- `docs/research/DQI_P008_REVERSIBLE_DECODER_SPECIFICATION.md`
- P005 core implementation report and P006 classical decoder report:
  `docs/research/DQI_P005_CORE_IMPLEMENTATION_REPORT.md` and
  `docs/research/DQI_P006_CLASSICAL_DECODER_IMPLEMENTATION_REPORT.md`
- `docs/research/DQI_P007_INDEPENDENT_CORRECTNESS_AUDIT.md`
- P009–P019 primitive, polynomial, division, and EEA reports:
  `DQI_P009_REVERSIBLE_FINITE_FIELD_PRIMITIVES_REPORT.md`,
  `DQI_P010_REVERSIBLE_POLYNOMIAL_ARITHMETIC_REPORT.md`,
  `DQI_P011_REVERSIBLE_POLYNOMIAL_EVALUATION_REPORT.md`,
  `DQI_P012_REVERSIBLE_POLYNOMIAL_DIVISION_REPORT.md`,
  `DQI_P013_REVERSIBLE_EEA_FOUNDATION_REPORT.md`,
  `DQI_P014_EEA_STATE_CAPACITY_AND_ITERATION_CONTRACT.md`,
  `DQI_P015_CAPACITY_GENERALIZED_REVERSIBLE_DIVISION_REPORT.md`,
  `DQI_P016_CAPACITY_GENERALIZED_REVERSIBLE_EEA_SINGLE_STEP_REPORT.md`,
  `DQI_P017_ITERATIVE_EEA_STATE_CLOSURE_AND_COMPOSITION_FEASIBILITY.md`,
  `DQI_P018_BOUNDED_ITERATIVE_REVERSIBLE_EEA_CONTROLLER_REPORT.md`,
  and `DQI_P019_INDEPENDENT_ITERATIVE_EEA_AUDIT_REPORT.md`
- `docs/research/DQI_P020_ZERO_SYNDROME_HANDLING_REPORT.md`
- `docs/research/DQI_P021_ERROR_LOCATOR_POLYNOMIAL_REPORT.md`
- `docs/research/DQI_P022_ERROR_EVALUATOR_POLYNOMIAL_REPORT.md`
- `docs/research/DQI_P023_ERROR_LOCATION_ROOT_EVALUATION_REPORT.md`
- `docs/research/DQI_P024_ERROR_MAGNITUDE_COMPUTATION_REPORT.md`

### Actual source and tests

Inspected the corresponding current source and tests for the mathematical
field, syndrome, classical polynomial/decoder, P009–P013 arithmetic
relations, P018/P020 iterative EEA, P021 locator, P022 evaluator, P023
location search, and P024 magnitude recovery. The main integration
interfaces and relevant tests inspected were:

- `src/dqi_decoder/field.py`, `polynomial.py`, `syndrome.py`, `decoder.py`
- `src/dqi_decoder/reversible_primitives.py`,
  `reversible_polynomial.py`, `reversible_evaluation.py`,
  `reversible_division.py`, `reversible_eea.py`
- `src/dqi_decoder/iterative_eea.py`, `locator_polynomial.py`,
  `error_evaluator.py`, `error_locations.py`, `error_magnitudes.py`
- Their corresponding `tests/dqi_decoder/test_*.py` modules, including
  `test_field.py`, `test_polynomial.py`, `test_syndrome.py`,
  `test_decoder.py`, and the P009–P024 focused tests.

### Primary mathematical evidence

The DQI-specific primary reference is Nicholas C. Rubin et al.,
*Leveraging verifiable structure in quantum circuits to find more efficient
compilations with agentic AI*, [arXiv:2610.23832v2](https://arxiv.org/abs/2610.23832v2),
versioned HTML §III.2.2, Eqs. (39)–(40) and its three decoder steps.
Equation (39) establishes the field and syndrome convention; Eq. (40) and
the accompanying prose establish the key equation and locator; the Chien
search and Forney step specify inverse-location evaluation and recovery
from the evaluator and formal derivative. P024 derives the exact magnitude
ratio from these conventions. The paper is mathematical evidence, not an
official verifier or local circuit artifact.

## 4. Component compatibility matrix

All coefficients and field symbols below are integers in GF(2^12), with
polynomial-basis modulus `0x1053`. Polynomial registers are low-degree first.
All components are classical Python mathematical/register models; none is a
quantum circuit.

| Stage | Input contract | Output and capacity | Normalization / error conditions | Input preservation |
|---|---|---|---|---|
| Syndrome intake | Non-string `Sequence[int]`, exactly 70 field elements | Immutable 70-element tuple | Non-sequence/string/bytes -> `unsupported_input`; wrong width/type/value -> `invalid_input` | Mutable input sequences are copied; not changed |
| P020 EEA controller | Nonzero fixed-width 70-slot syndrome; zero tuple handled by P020 | `BoundedEEAResult` for nonzero or `ZeroSyndromeTerminal` for zero; state widths `(71,70,35,35,36,36)` | Standard `z^70,S` initialization, threshold 35, max 35 rounds; invariant failures fail closed | Retains exact syndrome in result |
| P021 locator | Nonzero P020 EEA result and exact 36-slot zero target | Preserved EEA object and normalized 36-slot locator | Final `t1` Bézout coefficient scaled to constant one; degree ≤35; rejects zero terminal and invalid EEA states | EEA result is returned unchanged; target is caller-owned immutable tuple |
| P022 evaluator | Nonzero 70-slot syndrome, normalized 36-slot locator, exact 70-slot target | Preserved operands and 70-slot evaluator | `Omega=(S*Lambda) mod z^70`; coefficients 0–69 retained; validates field values and widths | Returns input values unchanged |
| P023 locations | Normalized 36-slot locator | `ErrorLocationResult` with ascending positions and full scan count 4095 | Tests `Lambda(alpha^-j)` for `j=0..4094`; accepts only exactly degree-many distinct roots, max 35; rejects repeated/incomplete roots | Locator retained exactly |
| P024 magnitudes | Syndrome, locator, evaluator, P023 result | Ascending tuple of `(position, magnitude)` pairs, at most 35 | Verifies evaluator product, root set, derivative denominator, and degree bound; rejects zero denominator/magnitude and zero-syndrome terminal | Inputs retained; P011/P022 model scratch cleanup |
| Error reconstruction | Validated P024 pairs | Exact 4095-slot error vector | Rejects duplicate/out-of-range positions and invalid/zero magnitudes | Constructs a new tuple; no input is mutated |
| Final verification | Reconstructed error vector and original syndrome | Exact 70-slot recomputed syndrome, compared for equality | Mismatch -> `verification_failure`; no partial result returned | Source syndrome remains unchanged |

The full EEA/locator/evaluator/root/magnitude chain is implemented using
these compatible fixed widths. The older `decode_error` API remains
available and unchanged; the new pipeline deliberately calls P020–P024
instead of substituting the older monolithic P006 decoder.

## 5. End-to-end mathematical pipeline

For the source-defined syndrome:

```text
s_i = sum_(j=0)^4094 e_j alpha^((i+1)j), i=0,...,69
S(z) = sum_(i=0)^69 s_i z^i
Lambda(z) S(z) == Omega(z) (mod z^70)
Lambda(z) proportional to product_(j:e_j != 0)(1-alpha^j z)
position j iff Lambda(alpha^(-j)) = 0
e_j = Omega(alpha^(-j)) / Lambda'(alpha^(-j))
```

The input entry point consumes an already computed syndrome, matching the
existing classical decoder API. Independent test-local arithmetic creates
syndromes from chosen error patterns. For nonzero input, the implementation:

1. Runs P020's standard initialized bounded EEA.
2. Uses P021 to normalize its final locator coefficient into a 36-slot,
   constant-one locator.
3. Uses P022 to compute the low 70 coefficients of `S*Lambda`.
4. Uses P023 to find and validate all distinct inverse roots.
5. Uses P024 to recover the magnitude at each corresponding position.
6. Reconstructs a 4095-element tuple, initially zero, and places each
   nonzero magnitude at its returned position.
7. Recomputes all 70 syndromes with the existing P005 `compute_dqi_syndrome`
   and requires exact equality to the input tuple before returning success.

The independent test oracle separately calculates syndrome contributions,
and then reconstructs them from returned position-magnitude pairs. Thus
production validation and independent test evidence are distinct.

## 6. Public API and terminal states

New module: `src/dqi_decoder/full_decoder.py`.

```python
FullDecodeStatus = Literal[
    "no_error",
    "decoded",
    "invalid_input",
    "unsupported_input",
    "decoding_failure",
    "verification_failure",
]

@dataclass(frozen=True)
class FullDecodeResult:
    status: FullDecodeStatus
    syndrome: tuple[int, ...] | None
    error_symbols: tuple[int, ...] | None = None
    error_positions: tuple[int, ...] | None = None
    position_magnitudes: tuple[tuple[int, int], ...] | None = None
    locator_polynomial: tuple[int, ...] | None = None
    evaluator_polynomial: tuple[int, ...] | None = None
    detail: str | None = None

def decode_syndrome(syndromes: Sequence[int]) -> FullDecodeResult: ...
```

Terminal behavior:

- `no_error`: P020's explicit terminal is verified; `syndrome` is retained,
  all derived payload fields are `None`. No locator/evaluator/root/magnitude
  or full error-vector output is fabricated.
- `decoded`: returned only after all P020–P024 stages and final syndrome
  equality pass. It contains the full error vector, ascending positions,
  position-magnitude pairs, normalized locator, and evaluator.
- `invalid_input`: sequence shape or field element validation failed.
- `unsupported_input`: input representation is outside the non-string
  `Sequence[int]` API (for example scalar, iterator, string, or bytes).
- `decoding_failure`: a supported mathematical/register component rejects
  the candidate or cannot establish the expected root/magnitude set.
- `verification_failure`: an intermediate preservation/output contract or
  final reconstructed-syndrome check fails.

All non-success terminal states keep output payloads unset and expose a
human-readable `detail`; no broad exception handler converts unexpected
implementation errors into successful results. No claim is made that every
possible off-promise syndrome or failure mode is exhaustively classified.
For arbitrary valid 70-element syndromes, a decoding failure does not prove
that the syndrome is outside the promised radius-35 domain.

## 7. Input preservation and no-error isolation

Input validation makes a fresh immutable tuple. P020's result must retain
the same tuple. P021 must return the same EEA result object and exact target
width; P022's input values must match the originals; P023/P024 results must
refer to the same locator/evaluator and complete positions. P024 magnitude
positions must equal the complete P023 ordered position tuple and stay
within the capacity. The reconstructed vector is local to the function.
Tests confirm tuple and mutable-list inputs are not changed and repeated
calls are deterministic.

Zero input is passed through P020 and accepted only if it returns
`terminal_outcome="no_error"`, unchanged syndrome, no EEA state, zero active
rounds, empty trace, and `"not_allocated"` scratch status. Tests patch P021–
P024 entry points and verify none is called on this branch.

## 8. Independent end-to-end testing

The P025 test-local oracle uses carryless integer multiplication and
explicit reduction modulo `0x1053`, independent exponentiation, and direct
syndrome summation over the sparse position-magnitude pairs. It does not use
the production decoder or production syndrome builder to generate expected
syndromes. It independently reconstructs syndrome values from recovered
position-magnitude outputs. The existing production `compute_dqi_syndrome`
is separately exercised as the runtime final consistency check.

P025 coverage includes:

- The zero error pattern, zero syndrome, P020 terminal, and no fabricated
  locator/evaluator/location/magnitude/error-vector outputs.
- Single errors at positions 0, interior positions, and 4094, with differing
  nonzero magnitudes.
- Two and five error patterns including both endpoints and varied values.
- A weight-35 pattern and independent reconstruction of all 70 syndrome
  values.
- Reordering of equivalent sparse input errors and repeated-run
  determinism.
- Immutable tuple and mutable list input preservation.
- Wrong syndrome width, invalid field element, and unsupported input
  representations.
- A deterministic weight-36 sample. The observed result is
  `decoding_failure` because its locator did not have a complete set of
  distinct roots; it returns no partial payload. It is not claimed that all
  over-radius syndromes must fail this way: a candidate is successful only
  if it passes the full supported checks.
- Corrupted evaluator, incomplete/repeated-root failure, duplicate P024
  position mapping, and injected final syndrome mismatch.

The deterministic GF(2^12) vectors are samples, not exhaustive coverage of
the field, all positions, or all error patterns. No exhaustive DQI
configuration claim is made. Duplicate/malformed sparse position lists are
not accepted by this syndrome-input API; malformed or duplicate outputs
from the P023/P024 stages are checked and rejected.

## 9. Validation results

All final test runs below passed with zero failures, errors, and skips.

| Scope | Command | Result |
|---|---|---|
| P025 focused tests | `PYTHONPATH=src python -m unittest discover -s tests/dqi_decoder -p 'test_full_decoder.py' -v` | 16 tests, 6 subtests, 0 failures/errors/skips; 18.109 s |
| P009–P024 and P005–P007 classical regressions | `PYTHONPATH=src:tests/dqi_decoder python -` with the selector runner below | 149 tests, 5,652 subtests, 0 failures/errors/skips; 64.570 s |
| Complete DQI package | `PYTHONPATH=src python -` with the discovery runner below | 165 tests, 5,658 subtests, 0 failures/errors/skips; 82.167 s |

The regression runner selected:

```text
test_reversible_primitives
test_reversible_polynomial
test_reversible_evaluation
test_reversible_division
test_reversible_eea
test_iterative_eea
test_locator_polynomial
test_error_evaluator
test_error_locations
test_error_magnitudes
test_field
test_polynomial
test_syndrome
test_decoder
```

The regression runner was:

```sh
PYTHONPATH=src:tests/dqi_decoder python - <<'PY'
import sys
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
    'test_field', 'test_polynomial', 'test_syndrome', 'test_decoder',
)
suite = unittest.defaultTestLoader.loadTestsFromNames(selectors, module=None)
result = unittest.TextTestRunner(
    stream=sys.stdout, verbosity=1, resultclass=CountingResult
).run(suite)
print(
    f'P009-P024/classical regression: tests={result.testsRun}, '
    f'subtests={result.subtests_run}, failures={len(result.failures)}, '
    f'errors={len(result.errors)}, skipped={len(result.skipped)}'
)
sys.exit(not result.wasSuccessful())
PY
```

The complete-package runner was:

```sh
PYTHONPATH=src python - <<'PY'
import sys
import unittest

class CountingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.subtests_run = 0

    def addSubTest(self, test, subtest, err):
        self.subtests_run += 1
        super().addSubTest(test, subtest, err)

suite = unittest.defaultTestLoader.discover('tests/dqi_decoder')
result = unittest.TextTestRunner(
    stream=sys.stdout, verbosity=1, resultclass=CountingResult
).run(suite)
print(
    f'Full DQI suite: tests={result.testsRun}, '
    f'subtests={result.subtests_run}, failures={len(result.failures)}, '
    f'errors={len(result.errors)}, skipped={len(result.skipped)}'
)
sys.exit(not result.wasSuccessful())
PY
```

Both custom runners count `addSubTest` calls, print test/subtest/failure/
error/skip counts, and exit nonzero on failure. The first regression-runner
attempt omitted `tests/dqi_decoder` from `PYTHONPATH` and ended with 14
test-loader `ModuleNotFoundError`s before tests ran. The corrected
regression command above passed all 149 tests. This was a runner invocation
issue, not a code/test failure.

Static checks:

- `PYTHONPYCACHEPREFIX=/tmp/p025-pycache python -m py_compile src/dqi_decoder/full_decoder.py tests/dqi_decoder/test_full_decoder.py` — passed.
- `git diff --check` — passed.
- `rg '[[:blank:]]+$' src/dqi_decoder/full_decoder.py tests/dqi_decoder/test_full_decoder.py` — no trailing whitespace.

No warnings were reported by the successful runs.

## 10. Limitations and readiness

The end-to-end integration agrees with independently constructed
GF(2^12) vectors through weight 35 and rejects the recorded weight-36 sample
without exposing a partial result. The finite tests do not establish every
syndrome's behavior. In particular, off-promise input behavior is not a
proof that the syndrome cannot have an alternative correctable
representation, and the `"decoding_failure"` status must not be interpreted
as a mathematical proof of uncorrectability.

The implementation uses immutable Python tuples and P009–P024
register-relation models. It is not a composed quantum circuit; its local
scratch checks do not prove coherent cleanup, phase correctness, or the
paper's complete workspace lifecycle. Official serialization, verifier
compatibility, hardware execution, and official fixtures remain unavailable
or untested.

P025 does **not** establish:

- A quantum circuit.
- Gate-level reversibility.
- Official verifier compatibility.
- Hardware execution.
- P008 readiness.

P008 overall readiness remains **PARTIAL**. P025 closes only the bounded
classical syndrome-to-error integration path. No P026 work was started.
