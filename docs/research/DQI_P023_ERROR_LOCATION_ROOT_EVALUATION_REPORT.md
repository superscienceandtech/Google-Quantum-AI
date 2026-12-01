# DQI-P023 — Error-Location Root Evaluation

## 1. Objective, scope, and result

**P023 status: PASS for the bounded classical root-evaluation component and
its tested domain.** This result does not establish a quantum circuit or
gate-level reversibility.

The implementation searches the P021 normalized locator at the
DQI-specified inverse evaluation points and returns the corresponding
zero-based error positions only when it finds a complete set of distinct
roots. It rejects malformed locators, the P020 no-error terminal, repeated
or nonsplitting locators, and over-capacity root results; it never returns a
partial root list as success.

No P024 work was started.

## 2. Repository baseline

Observed before and after P023:

| Item | Value |
|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` |
| Branch | `feat/dqi-decoder` |
| HEAD | `a93ba81850d9a017297f65d254527732b0112fa3` |
| Staged paths | None |
| README SHA-256 | `6fc9e83d0fb74d8f163fbd1c0fb0d0da246bd33e218e86ee56bd78ec15379027` |

Pre-existing tracked modifications to `src/dqi_decoder/iterative_eea.py`
and `tests/dqi_decoder/test_iterative_eea.py`, along with P020–P022
untracked artifacts, Python caches, and `src/invsqrt_opt/`, were preserved.
No pre-existing file was modified or deleted.

## 3. Evidence inspected

Reviewed the live P008, P019, P020, P021, and P022 reports; relevant P009–
P022 code and tests; and the classical decoder, syndrome, polynomial, and
field contracts. Relevant implementation/test files inspected included:

- `src/dqi_decoder/field.py`
- `src/dqi_decoder/polynomial.py`
- `src/dqi_decoder/syndrome.py`
- `src/dqi_decoder/decoder.py`
- `src/dqi_decoder/reversible_primitives.py` and
  `tests/dqi_decoder/test_reversible_primitives.py`
- `src/dqi_decoder/reversible_polynomial.py` and
  `tests/dqi_decoder/test_reversible_polynomial.py`
- `src/dqi_decoder/reversible_evaluation.py` and
  `tests/dqi_decoder/test_reversible_evaluation.py`
- `src/dqi_decoder/reversible_division.py` and its tests
- `src/dqi_decoder/reversible_eea.py` and its tests
- `src/dqi_decoder/iterative_eea.py` and
  `tests/dqi_decoder/test_iterative_eea.py`
- `src/dqi_decoder/locator_polynomial.py` and
  `tests/dqi_decoder/test_locator_polynomial.py`
- `src/dqi_decoder/error_evaluator.py` and
  `tests/dqi_decoder/test_error_evaluator.py`
- `tests/dqi_decoder/test_field.py`
- `tests/dqi_decoder/test_syndrome.py`
- `tests/dqi_decoder/test_polynomial.py`
- `tests/dqi_decoder/test_decoder.py`

### Primary evidence

The DQI-specific primary source is Nicholas C. Rubin et al.,
*Leveraging verifiable structure in quantum circuits to find more efficient
compilations with agentic AI*, arXiv:2610.23832v2,
[versioned HTML](https://arxiv.org/html/2610.23832v2), §III.2.2.
The relevant text was directly checked against that version:

- Eq. (39) and surrounding text define the field, its little-endian
  polynomial basis, evaluation points `alpha_j = alpha^j` for
  `j=0,...,m-1`, and syndromes
  `s_i = sum_j e_j alpha^((i+1)j)`.
- Eq. (40) and the decoder steps specify the locator factor product
  proportional to `product_(i:e_i != 0)(1 - alpha_i z)`.
- The Chien-search step explicitly evaluates
  `sigma(alpha_i^-1)` at each of the `m` positions and says a zero identifies
  an error location.

The P008 repository specification transcribes these conventions and records
`m=4095`, `ell=35`, and the same equations. P006 implements the inverse
evaluation convention; P007's audit maps the roots back to positions and
checks the decoder against an independent oracle. These repository reports
are secondary corroboration, not substitutes for the primary source.

## 4. Mathematical contract

### 4.1 Locator register

- The locator register is the P021 fixed-width tuple of exactly 36 GF(2^12)
  coefficients.
- Tuple index `k` stores the coefficient of `z^k` (low-degree-first).
- The normalization is `Lambda(0)=1`; the constant coefficient must equal
  one.
- Its effective degree is the index of its highest nonzero coefficient and
  must be at most 35.
- Trailing zero coefficients are permitted padding and are retained exactly
  in the returned locator tuple; they do not increase its degree.
- An all-zero tuple is invalid because it is not normalized.

### 4.2 Field and position convention

- The field has 4096 elements, with polynomial basis
  `(1, alpha, ..., alpha^11)` and modulus `0x1053`.
- The field element `alpha` is represented by integer `0b10`.
- The DQI source orders coordinate points as
  `alpha_j = alpha^j`, with `j=0,...,4094`.
- The syndrome exponent `(i+1)j` ties coordinate index `j` directly to
  that zero-based point order; there is no reversal or offset.
- The source locator factor `(1 - alpha^j z)` has its root at
  `z = alpha^-j`. In characteristic two, the factor coefficients are
  `(1, alpha^j)`.
- The primitive element has order 4095. The existing field tests verify
  `alpha^4095=1` and exclude the proper orders using all prime factors of
  4095.

The exact root predicate and mapping are therefore:

```text
position j is returned iff Lambda(alpha^(-j)) = 0,
for integer j in [0, 4094].
```

The scan visits all 4095 nonzero field elements. Every nonzero element is
one of the enumerated points. The normalized constant term excludes a root
at zero, so there are no other field-valued roots outside this DQI position
domain. A polynomial that does not split into the required simple roots
within this domain is rejected by the root-count contract.

### 4.3 Root-count and no-root behavior

For a promised error pattern, the locator product has one distinct factor
per nonzero error symbol. Its degree therefore equals the number of
distinct error positions, at most 35. A valid nonconstant locator must
produce exactly `degree(Lambda)` distinct roots in the DQI position domain.
This equality is a consequence of the source factor product and is also the
classical decoder's fail-closed check; it is not inferred from generic
Reed–Solomon conventions.

- The degree-zero normalized locator `Lambda=1` has no roots and returns an
  empty position tuple. This result is not the P020 terminal record.
- A nonconstant locator with no roots, repeated roots, or an incomplete set
  of roots raises `NoErrorLocations`; it does not return a partial list.
- A root count above 35 raises `NoErrorLocations`. With a valid 36-slot
  locator and the degree-equality condition this cannot occur naturally;
  the guard protects against inconsistent evaluation behavior.
- A repeated factor has fewer distinct roots than polynomial degree and is
  rejected.

## 5. Implementation and API

Created `src/dqi_decoder/error_locations.py`:

```python
DQI_ERROR_POSITION_COUNT: int
DQI_MAX_ERROR_LOCATIONS: int
DQI_PRIMITIVE_ELEMENT: int

class NoErrorLocations(RuntimeError): ...

@dataclass(frozen=True)
class ErrorLocationResult:
    locator: PolynomialRegister
    positions: tuple[int, ...]
    evaluated_points: int

evaluate_error_locations(
    locator: PolynomialRegister | ZeroSyndromeTerminal,
) -> ErrorLocationResult
```

The implementation validates exact width, field element type/range, and
constant-term-one normalization before evaluating. It computes
`alpha^-j` by starting at one for position zero and multiplying by
`alpha^-1` at each subsequent zero-based position. At each point it reuses
P011's `xor_accumulate_polynomial_evaluation` with a zero one-element
target. The P011 primitive preserves its polynomial input, accumulates the
evaluation, reverses Horner scratch, and raises if scratch is not zero.

The scan accumulates positions locally and returns them in ascending index
order only after all 4095 points have been checked and the root-count
condition passes. The result also retains the validated fixed-width locator
and reports the scan count. Invalid inputs and incomplete root sets produce
explicit errors before a successful result is exposed. A P020
`ZeroSyndromeTerminal` is rejected before locator validation or evaluation.

No P021/P022 source or test was modified.

### Capability labels

| Capability | Status | Evidence |
|---|---|---|
| DQI-specific inverse-root and position convention | **IMPLEMENTED** | Primary-source equation and Chien-search text; independent test oracle |
| Full 4095-position root evaluation | **IMPLEMENTED** | P011 evaluation primitive invoked for every candidate index |
| Fixed-width normalized locator validation | **IMPLEMENTED** | 36-slot/constant-one validation and invalid-input tests |
| Complete distinct-root requirement and over-capacity rejection | **IMPLEMENTED** | Degree/root-count guard, repeated-root and injected over-capacity tests |
| Input preservation and modeled evaluation scratch cleanup | **IMPLEMENTED** | Locator returned unchanged by value; P011 cleanup contract verified per evaluation |
| Quantum circuit and gate-level reversibility | **NOT IMPLEMENTED** | Not part of this phase |
| Complete DQI decoder / Forney magnitudes | **NOT IMPLEMENTED** | Explicitly out of scope |
| Official verifier compatibility | **BLOCKED** | Official executable interface and verifier evidence remain unavailable |

## 6. Independent test methodology and coverage

The test-local oracle implements GF(2^12) carryless multiplication and
explicit reduction modulo `0x1053`, field exponentiation/inversion,
low-degree-first polynomial multiplication, and independent Horner
evaluation. It does not call production field arithmetic, P011 evaluation,
or the production root-search implementation when constructing expected
roots.

The P023 test module contains **15 test methods and 7 subtest cases**. It
covers:

- Constant-one locator with no roots.
- A normalized nonconstant quadratic with no field roots, independently
  checked at every nonzero field element and rejected by the implementation.
- Roots at positions zero and 4094, multiple distinct roots, repeated roots,
  and trailing zero padding.
- A zero-root polynomial rejected by the normalization contract.
- Invalid width, field value/type, and normalization.
- P020 terminal rejection.
- Input preservation and deterministic repeated calls.
- The complete candidate-point sequence, checked to be a permutation of all
  4095 nonzero field elements.
- Over-capacity rejection using an injected evaluator response; this tests
  the defensive guard, not a naturally possible valid degree-35 polynomial.
- Integration with a P021-created locator from an independently constructed
  syndrome vector.
- Invocation of P011's evaluation primitive exactly 4095 times for a
  successful search.

No reduced-field exhaustive test is claimed or used to establish the
position mapping. The exhaustive-domain claims are narrowly scoped:

| Domain | Field size | Coverage |
|---|---:|---|
| Candidate evaluation points | 4096 | Exhaustively checks all 4095 nonzero field elements are visited exactly once; a mocked non-root response isolates point-sequence verification |
| Rootless quadratic oracle | 4096 | Independently evaluates the selected degree-2 polynomial at all 4095 nonzero elements; deterministic polynomial, not exhaustive polynomial coverage |
| Other GF(2^12) locators | 4096 | Fixed deterministic vectors for endpoint, multiple-root, repeated-root, padding, and P021-integration cases; sampled, not exhaustive |

## 7. Regression and validation results

All final test runs passed with zero failures, errors, or skipped tests.
Focused selectors used the exact form
`PYTHONPATH=src python -m unittest discover -s tests/dqi_decoder -p '<file>' -v`.

| Scope | Test selector | Tests | Runtime |
|---|---|---:|---:|
| P023 root evaluation | `test_error_locations.py` | 15; 7 subtests | 9.947 s |
| P009 field primitives | `test_reversible_primitives.py` | 9 | 0.085 s |
| P010 polynomial arithmetic | `test_reversible_polynomial.py` | 6 | 0.118 s |
| P011 polynomial evaluation | `test_reversible_evaluation.py` | 7 | 0.945 s |
| P012/P015 division | `test_reversible_division.py` | 10 | 12.801 s |
| P013/P016 EEA | `test_reversible_eea.py` | 9 | 34.660 s |
| P018/P020 iterative EEA | `test_iterative_eea.py` | 10 | 11.549 s |
| P021 locator | `test_locator_polynomial.py` | 14 | 9.526 s |
| P022 evaluator | `test_error_evaluator.py` | 17 | 0.443 s |
| Classical field | `test_field.py` | 12 | 0.744 s |
| Classical polynomial | `test_polynomial.py` | 7 | 0.010 s |
| Classical syndrome | `test_syndrome.py` | 5 | 2.828 s |
| Classical decoder | `test_decoder.py` | 13 | 10.982 s |
| Full DQI package | `PYTHONPATH=src python -m unittest discover -s tests/dqi_decoder -v` | 134 | 68.856 s |

A second full-suite run using a `unittest.TextTestResult` subclass to count
subtests reported **134 tests, 5,644 subtests, 0 failures, 0 errors, 0
skipped; 59.397 s**. The P023-only count run reported **15 tests, 7
subtests, 0 failures, 0 errors, 0 skipped; 5.592 s**.

Static validation passed:

- `PYTHONPYCACHEPREFIX=/tmp/p023-pycache python -m py_compile src/dqi_decoder/error_locations.py tests/dqi_decoder/test_error_locations.py`
- `git diff --check`

No warnings were reported.

## 8. Files created, modified, and untouched

Created:

- `src/dqi_decoder/error_locations.py`
- `tests/dqi_decoder/test_error_locations.py`
- `docs/research/DQI_P023_ERROR_LOCATION_ROOT_EVALUATION_REPORT.md`

Modified for P023: **none**.

Pre-existing P020/P021/P022 artifacts, `src/invsqrt_opt/`, Python caches,
README contents, and the P020 tracked source/test changes were left
untouched.

## 9. Limitations and readiness

The implementation is a classical Python model. Calling P011's modeled
compute/accumulate/uncompute relation for each field point does not prove a
gate-level circuit, phase correctness, or coherent cleanup of a composed
quantum search.

This work does not establish:

- A quantum circuit.
- Gate-level reversibility.
- A complete DQI decoder.
- Forney error magnitudes.
- Official verifier compatibility.
- P008 readiness.

P008 overall readiness remains **PARTIAL**. The P023 root-evaluation
convention is no longer an unresolved mathematical blocker for the bounded
classical component, but circuit architecture, complete cleanup, later
decoder stages, and official interface/verifier evidence remain unresolved.

No staging, commit, push, branch switch, history modification, deletion,
cleanup, or unrelated test execution occurred.
