# DQI-P024 — Error-Magnitude Computation and Forney Evaluation Contract

## 1. Execution summary

**P024 status: PASS for the bounded classical GF(2^12) register-model
magnitude computation and tested domain.**

The DQI-specific magnitude relation is derived from the paper-defined
syndrome sequence, locator factors, key equation, and Forney-recovery step.
For each zero-based error position `j`, the codeword symbol is
`X_j = alpha^j`, the locator root is `x_j = X_j^-1 = alpha^-j`, and the
recovered magnitude is

```text
e_j = Omega(x_j) / Lambda'(x_j).
```

In characteristic two, the minus sign from differentiating the locator
factor is equal to plus. No additional `alpha^j` factor, reciprocal,
exponent offset, sign, or independent normalization is needed. The
implementation validates the syndrome/evaluator relation, locator and P023
root result, rejects zero denominators and zero magnitudes at reported roots,
and returns an ascending position-to-field-element mapping.

This PASS is scoped to the classical component and independently tested
vectors. It does not establish a quantum circuit or P008 readiness.

## 2. Baseline and change control

| Item | Before work | At completion |
|---|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` | Same |
| Branch | `feat/dqi-decoder` | `feat/dqi-decoder` |
| HEAD | `a93ba81850d9a017297f65d254527732b0112fa3` | Same |
| Staged paths | None | None |
| Existing tracked modifications | `src/dqi_decoder/iterative_eea.py`, `tests/dqi_decoder/test_iterative_eea.py` | Preserved |
| README SHA-256 | `6fc9e83d0fb74d8f163fbd1c0fb0d0da246bd33e218e86ee56bd78ec15379027` | Same |

Created for P024:

- `src/dqi_decoder/error_magnitudes.py`
- `tests/dqi_decoder/test_error_magnitudes.py`
- `docs/research/DQI_P024_ERROR_MAGNITUDE_COMPUTATION_REPORT.md`

No pre-existing source, test, or report was modified or deleted. Existing
P020–P023 artifacts, untracked Python caches, `src/invsqrt_opt/`, README
content, and the two pre-existing tracked changes were left untouched. No
dependency or quantum SDK was added. No stage, commit, push, branch switch,
merge, reset, clean, or history modification occurred.

## 3. Evidence inspected

### Reports and primary source

- `docs/research/DQI_P008_REVERSIBLE_DECODER_SPECIFICATION.md`
- `docs/research/DQI_P020_ZERO_SYNDROME_HANDLING_REPORT.md`
- `docs/research/DQI_P021_ERROR_LOCATOR_POLYNOMIAL_REPORT.md`
- `docs/research/DQI_P022_ERROR_EVALUATOR_POLYNOMIAL_REPORT.md`
- `docs/research/DQI_P023_ERROR_LOCATION_ROOT_EVALUATION_REPORT.md`
- `docs/research/DQI_P007_INDEPENDENT_CORRECTNESS_AUDIT.md`
- Nicholas C. Rubin et al., *Leveraging verifiable structure in quantum
  circuits to find more efficient compilations with agentic AI*,
  [arXiv:2610.23832v2](https://arxiv.org/abs/2610.23832v2),
  versioned HTML §III.2.2, Eqs. (39)–(40), and the accompanying decoder
  steps. The public versioned HTML was directly inspected. It is primary
  mathematical evidence, not an official verifier or local circuit artifact.

### Source and tests

Inspected the relevant live source and tests:

- Field and classical polynomial math: `src/dqi_decoder/field.py`,
  `src/dqi_decoder/polynomial.py`, `tests/dqi_decoder/test_field.py`,
  `tests/dqi_decoder/test_polynomial.py`.
- Syndrome and classical decoder: `src/dqi_decoder/syndrome.py`,
  `src/dqi_decoder/decoder.py`, `tests/dqi_decoder/test_syndrome.py`,
  `tests/dqi_decoder/test_decoder.py`.
- P009/P010/P011 register relations: `src/dqi_decoder/reversible_primitives.py`,
  `src/dqi_decoder/reversible_polynomial.py`,
  `src/dqi_decoder/reversible_evaluation.py`,
  `tests/dqi_decoder/test_reversible_primitives.py`,
  `tests/dqi_decoder/test_reversible_polynomial.py`,
  `tests/dqi_decoder/test_reversible_evaluation.py`.
- P020–P023 interfaces and regressions: `src/dqi_decoder/iterative_eea.py`,
  `src/dqi_decoder/locator_polynomial.py`,
  `src/dqi_decoder/error_evaluator.py`,
  `src/dqi_decoder/error_locations.py`,
  and their corresponding tests.

P014–P019 EEA and division details were not changed or reinterpreted; this
component consumes the established P021–P023 results.

## 4. Mathematical contract

### 4.1 DQI syndrome and field convention

The primary source §III.2.2, Eq. (39), sets
`(m,n,b)=(4095,70,12)`, uses GF(2^12) in the little-endian polynomial basis
modulo `alpha^12 + alpha^6 + alpha^4 + alpha + 1`, and orders coordinates
as `alpha_j = alpha^j`, `j=0,...,4094`. It defines

```text
s_i = sum_(j=0)^4094 e_j alpha^((i+1)j), i=0,...,69.
S(z) = sum_(i=0)^69 s_i z^i.
```

The repository field representation uses modulus integer `0x1053`, with
`alpha` encoded as `0b10`. Syndrome coefficient tuple index `i` is the
coefficient of `z^i`. The syndrome sequence starts with exponent index
`i+1`, not `i`.

### 4.2 Locator and evaluator convention

P021 supplies the fixed-width 36-coefficient, low-degree-first locator with
constant coefficient one and degree at most 35. The primary source's Eq.
(40) defines

```text
Lambda(z) S(z) == Omega(z) (mod z^70),
Lambda(z) proportional to product_(j:e_j != 0) (1 - alpha^j z).
```

P022 implements the unique remainder by retaining product coefficients
0 through 69 in a 70-coefficient evaluator register. The normalized P021
locator is used unchanged; P022 applies no second normalization. This report
does not modify P022.

P023 maps zero-based position `j` to a locator root at
`x_j = alpha^(-j)`. Equivalently, the field element associated with the
error coordinate is `X_j=alpha^j`, and the root is its multiplicative
inverse. Positions are in `0..4094`; P023 checks the complete nonzero field
domain, returns only a complete distinct-root set, and rejects unsupported
or repeated-root locators. The locator's constant coefficient one excludes
zero as a root.

### 4.3 DQI-specific magnitude derivation

The primary source's §III.2.2 decoder step says that Forney recovery obtains
`e_i` from `Omega` and the formal derivative `sigma'` at a Chien-search
location. The exact ratio below is derived from the source's Eq. (39)
syndrome convention, Eq. (40) key equation and locator factors, and that
Forney-recovery step; it is not substituted from a generic Reed–Solomon
convention.

Let `X_j=alpha^j` and
`Lambda_j(z)=product_(k != j)(1-X_k z)`. Then
`Lambda(z)=(1-X_j z)Lambda_j(z)`. Expanding the defined syndrome polynomial:

```text
S(z) = sum_j e_j X_j sum_(r=0)^69 (X_j z)^r.
```

Multiplying by the locator and reducing modulo `z^70` uses
`(1-X_j z) sum_(r=0)^69 (X_j z)^r = 1-(X_j z)^70`, whose second term
vanishes modulo `z^70`. Thus

```text
Omega(z) == sum_j e_j X_j Lambda_j(z) (mod z^70).
```

At `x_i=X_i^-1`, all terms for `j != i` vanish because their locator factor
contains `(1-X_i x_i)`. The surviving term and derivative are

```text
Omega(x_i) = e_i X_i product_(k != i)(1-X_k x_i)
Lambda'(x_i) = -X_i product_(k != i)(1-X_k x_i).
```

The field has characteristic two, so `-X_i = X_i`; hence

```text
e_i = Omega(alpha^(-i)) / Lambda'(alpha^(-i)).
```

For `Lambda(z)=sum_k lambda_k z^k`, the characteristic-two formal derivative
is `Lambda'(z)=sum_(k odd) lambda_k z^(k-1)`; even-degree terms vanish.
The denominator is evaluated at the same inverse point as the numerator.
The coordinate element `alpha^i` is already accounted for in the
derivative identity: no extra multiplier or inverse multiplier is required.

P021 normalizes `Lambda(0)=1`; P022 uses that same locator in `Omega`.
Applying a common nonzero scale to both would cancel in the ratio, but this
implementation validates and consumes the established normalized P021/P022
convention. The first position uses point `1`; the last position `4094` uses
`alpha^(-4094)=alpha`. There is no position-specific correction.
Magnitudes are returned directly as polynomial-basis GF(2^12) field-element
integers; no conversion is applied.

## 5. Exceptional-case rules

| Condition | P024 behavior |
|---|---|
| P020 `ZeroSyndromeTerminal` | Rejects explicitly; no magnitude is fabricated |
| All-zero syndrome tuple | Rejects; callers must preserve the separate P020 no-error terminal |
| Nonzero syndrome with a constant-one locator/no roots | Rejects as unsupported magnitude state, not as “no error” |
| Locator not 36 coefficients, invalid coefficients, or constant coefficient not one | Rejects before returning a result |
| Evaluator not exactly 70 valid coefficients | Rejects |
| Evaluator differs from `(S*Lambda) mod z^70` | Rejects |
| Evaluator degree is not less than locator degree | Rejects; for `t` distinct nonzero error positions, each term in `Omega` has degree at most `t-1` |
| P023 result for a different locator, incomplete domain scan, malformed root list, unsupported position, or incomplete root set | Rejects |
| Root count over the 35-error capacity | Rejects; P023 itself does not emit such a result |
| Zero derivative at a reported root | Rejects; valid complete distinct roots imply a nonzero derivative, so this is defensive |
| Zero numerator at a reported root | Algebraically gives zero, but is inconsistent with a locator factor for a nonzero error symbol; rejects instead of returning a spurious zero error |

No partial position-to-magnitude mapping is returned on failure.

## 6. Implementation and API

Created `src/dqi_decoder/error_magnitudes.py`:

```python
@dataclass(frozen=True)
class ErrorMagnitudeResult:
    syndrome: PolynomialRegister
    locator: PolynomialRegister
    evaluator: PolynomialRegister
    locations: ErrorLocationResult
    position_magnitudes: tuple[tuple[int, int], ...]

class NoErrorMagnitudes(RuntimeError): ...

def recover_error_magnitudes(
    syndrome: PolynomialRegister | ZeroSyndromeTerminal,
    locator: PolynomialRegister,
    evaluator: PolynomialRegister,
    locations: ErrorLocationResult,
) -> ErrorMagnitudeResult: ...
```

The implementation requires the P008 70-coefficient nonzero syndrome,
P021's exact 36-coefficient normalized locator, P022's exact 70-coefficient
evaluator, and a P023 `ErrorLocationResult`. Before evaluating magnitudes it
recomputes P022's evaluator into a zero-initialized target and compares the
whole tuple. It then verifies that the P023 result refers to that locator,
covers all 4095 evaluation points, contains ascending unique in-range
positions, and supplies exactly `degree(Lambda)` roots. The evaluator's
effective degree must be less than the locator degree, as follows from
`Omega(z)=sum_j e_j alpha^j Lambda_j(z)` and
`degree(Lambda_j)=degree(Lambda)-1`. Each supplied
position is independently checked as a locator root; a degree-`d`
polynomial with `d` distinct roots has no additional roots and is square-free
at those roots.

For each validated position, the module evaluates `Omega` and `Lambda'` at
`alpha^(-j)`, checks the denominator, computes the field quotient, and
rejects a zero magnitude. Results remain in ascending position order. The
frozen result retains the validated input tuples and the P023 result; no
caller-owned tuple is mutated.

P024 owns no persistent scratch register. Its polynomial evaluations reuse
P011's Horner target-XOR primitive, which reverses its modeled scratch and
raises if any scratch remains nonzero. P024's evaluator consistency check
uses P022, whose full product scratch is uncomputed and checked. These are
classical register-model checks, not a gate-level uncomputation proof.
The API is module-local, consistent with P021–P023; the package initializer
was not changed.

## 7. Independent tests

The test-local oracle in `tests/dqi_decoder/test_error_magnitudes.py`
independently implements carryless polynomial multiplication and reduction
modulo `0x1053`, field exponentiation/inversion, polynomial convolution,
Horner evaluation, formal derivative, syndrome construction, and the
Forney ratio. It does not call production field, polynomial, decoder, or
magnitude helpers to calculate expected results. P023 supplies the interface
object for successful integration cases; expected positions and magnitudes
are derived from test-created error vectors, not from P024 output.

Coverage includes:

- Single errors at positions 0, an interior position, and 4094, with
  different nonzero magnitudes.
- Multiple errors, distinct magnitudes, and independent reconstruction of
  all 70 syndrome coefficients from returned positions and magnitudes.
- Maximum supported weight 35 and independent syndrome reconstruction.
- Zero-numerator and defensive zero-denominator rejection.
- Rejection when the evaluator degree is not below the locator degree.
- Repeated-root and forged/incomplete/unsupported P023-result rejection.
- Capacity overflow, invalid normalization/width/coefficient values,
  invalid evaluator width/content, and evaluator-locator mismatch.
- Zero-syndrome tuple and P020 no-error terminal isolation.
- Input preservation and deterministic repeated invocation.

The GF(2^12) cases are deterministic samples, not exhaustive field testing.
No reduced-field exhaustive magnitude test is claimed.

## 8. Validation results

All commands below completed with no warnings, failures, errors, or skipped
tests.

| Scope | Exact command | Result |
|---|---|---|
| P024 focused | `PYTHONPATH=src python -m unittest discover -s tests/dqi_decoder -p 'test_error_magnitudes.py' -v` | 15 tests, 8 subtests, 0 failures, 0 errors, 0 skipped; 7.264 s |
| P009–P023 plus classical regressions | `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_reversible_primitives test_reversible_polynomial test_reversible_evaluation test_reversible_division test_reversible_eea test_iterative_eea test_locator_polynomial test_error_evaluator test_error_locations test_field test_polynomial test_syndrome test_decoder -v` | 134 tests, 0 failures, 0 errors; 57.079 s |
| Complete DQI package | `PYTHONPATH=src python -` with the counting `unittest` runner below | 149 tests, 5,652 subtests, 0 failures, 0 errors, 0 skipped; 68.805 s |

The full-suite runner command was:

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

Static and whitespace checks:

- `PYTHONPYCACHEPREFIX=/tmp/p024-pycache python -m py_compile src/dqi_decoder/error_magnitudes.py tests/dqi_decoder/test_error_magnitudes.py` — passed.
- `git diff --check` — passed for tracked changes.
- `rg '[[:blank:]]+$' src/dqi_decoder/error_magnitudes.py tests/dqi_decoder/test_error_magnitudes.py` — no trailing whitespace.

## 9. Limitations and readiness

P024 establishes a paper-convention classical magnitude function for
well-formed, mutually consistent P021–P023 inputs. Tests demonstrate
deterministic GF(2^12) cases and reconstruction; they do not prove all
possible syndromes or official executable behavior. The versioned paper's
Forney step names the evaluator and derivative; this report explicitly
derives the ratio from its syndrome and locator definitions. No official
verifier, register serialization, or local quantum circuit is present.

This work does **not** establish:

- A quantum circuit.
- Gate-level reversibility or phase-correct uncomputation.
- A complete DQI decoder.
- Official verifier compatibility.
- P008 readiness.

P008 overall readiness remains **PARTIAL**. P024 closes only the bounded
classical error-magnitude computation gap. Phase correction, complete
end-to-end cleanup, circuit construction, and official interface evidence
remain outside this work.
