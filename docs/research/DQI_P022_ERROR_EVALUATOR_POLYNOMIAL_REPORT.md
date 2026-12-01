# DQI-P022 — Reversible Error-Evaluator Polynomial Construction

## 1. Execution summary

**P022 status: PASS for the bounded classical register-model evaluator
construction and tested domain.** This does not establish a quantum circuit,
gate-level reversibility, a complete DQI decoder, official verifier
compatibility, or competition readiness.

The evaluator convention is supported by P008 Eq. (40) and the existing
classical decoder checks:

```text
Omega(z) = (S(z) * Lambda(z)) mod z^70
```

Coefficients are low-degree-first over GF(2^12). The product is ordinary
polynomial convolution using the established field multiplication; the
remainder is the first 70 coefficients. P021's constant-term-one locator
normalization is used unchanged, with no additional evaluator scaling.
P020's zero-syndrome terminal is excluded and no evaluator is fabricated
for it.

## 2. Evidence reviewed

Inspected the live contents of:

- `docs/research/DQI_P008_REVERSIBLE_DECODER_SPECIFICATION.md`
- `docs/research/DQI_P019_INDEPENDENT_ITERATIVE_EEA_AUDIT_REPORT.md`
- `docs/research/DQI_P020_ZERO_SYNDROME_HANDLING_REPORT.md`
- `docs/research/DQI_P021_ERROR_LOCATOR_POLYNOMIAL_REPORT.md`
- `src/dqi_decoder/error_evaluator.py` (new P022 implementation)
- `src/dqi_decoder/locator_polynomial.py`
- `src/dqi_decoder/iterative_eea.py`
- `src/dqi_decoder/reversible_polynomial.py`
- `src/dqi_decoder/reversible_evaluation.py`
- `src/dqi_decoder/reversible_division.py`
- `src/dqi_decoder/reversible_primitives.py`
- `src/dqi_decoder/field.py`
- `src/dqi_decoder/polynomial.py`
- `src/dqi_decoder/syndrome.py`
- `src/dqi_decoder/decoder.py`
- Relevant tests for P009–P021 and the classical field, polynomial,
  syndrome, and decoder paths.

The primary-paper-backed mathematical definition is recorded in P008
§III.2.2, Eq. (40), and its EEA prose. P021 supplies the proven repository
mapping from the P018 standard EEA state to the normalized locator. The
classical `_key_equation` implementation scales both its current Bézout
coefficient and current remainder by the same locator normalization.
`test_decoder.py` independently checks the truncated locator-syndrome
product against the returned evaluator. These are mathematical and local
classical evidence, not quantum-circuit evidence.

## 3. Mathematical evaluator contract

### 3.1 Syndrome and locator conventions

- The syndrome polynomial is
  `S(z) = sum_(j=0)^69 s_j z^j`, with coefficient tuple index `j`
  representing the coefficient of `z^j`.
- P021 establishes the low-degree-first locator tuple, normalized to
  `Lambda(0) = 1`, with degree at most 35 and 36 fixed coefficient slots.
- The field is GF(2^12), represented in the polynomial basis modulo
  `0x1053`; field addition is XOR.
- Polynomial multiplication is the ordinary convolution over that field.

### 3.2 Key equation, truncation, and normalization

P008 Eq. (40) specifies
`Lambda(z) S(z) ≡ Omega(z) (mod z^(2ell))`. P008 sets `ell=35`, so the
modulus is `z^70`. Thus the unique degree-less-than-70 representative is
obtained by retaining coefficients 0 through 69 and discarding the
coefficients of degree 70 and higher.

The locator is already normalized to constant term one by P021. The
evaluator uses the same scale: there is no further normalization or
independent scalar factor. This agrees with the classical decoder, which
scales the current EEA remainder by the same inverse constant coefficient
used to normalize the locator.

### 3.3 Degree and capacity

For the supported register widths:

| Quantity | Bound |
|---|---:|
| Syndrome input | 1–70 coefficients; P008's full-width form has 70 |
| Normalized locator input | Exactly 36 coefficients; degree at most 35 |
| Full polynomial product scratch | `len(S) + 36 - 1`; at most 105 coefficients |
| Evaluator result | Exactly 70 coefficients, representing degrees 0–69 |
| Modulus/truncation exponent | `2ell = 70` |

The maximum full product support is degree 104, so the 105-slot full
convolution scratch is sufficient. The evaluator's degree is at most 69
because it is the remainder modulo `z^70`.

The evaluator is unique as the canonical remainder modulo `z^70`. Under
this operation's validation rules a zero evaluator cannot occur: a
nonzero syndrome has a lowest nonzero coefficient at some degree below 70,
and multiplying by a locator with constant coefficient one preserves that
lowest coefficient modulo `z^70`. The zero-syndrome case is a separate
P020 terminal and is rejected before computation.

## 4. Implementation and public API

Created `src/dqi_decoder/error_evaluator.py`:

```python
EVALUATOR_TRUNCATION_EXPONENT: int
EVALUATOR_REGISTER_WIDTH: int
MAX_EVALUATOR_PRODUCT_SCRATCH_WIDTH: int

xor_accumulate_error_evaluator(
    syndrome: PolynomialRegister | ZeroSyndromeTerminal,
    locator: PolynomialRegister,
    target: PolynomialRegister,
) -> tuple[PolynomialRegister, PolynomialRegister, PolynomialRegister]
```

The successful relation is:

```text
|S>|Lambda>|T_Omega>
  -> |S>|Lambda>|T_Omega XOR ((S * Lambda) mod z^70)>
```

Input validation requires:

- A nonempty tuple of 1–70 valid GF(2^12) syndrome coefficients.
  A shorter tuple retains its declared width and denotes zero coefficients
  at omitted high positions through degree 69.
- A nonzero syndrome; zero tuples and `ZeroSyndromeTerminal` are rejected
  explicitly.
- A 36-coefficient locator tuple with constant coefficient exactly one and
  valid field elements.
- A target tuple with exactly 70 valid field coefficients.

The implementation calls P010's full-width
`xor_accumulate_polynomial_multiply` into a fresh zeroed scratch target.
Only after that complete convolution is computed does it explicitly select
the low 70 coefficients for the evaluator. It XOR-accumulates those values
into a locally-created target tuple, then re-applies the full convolution
into the retained product scratch and verifies the scratch is zero. The
source tuples are immutable and returned with their values preserved.
Validation occurs before computation or target construction; no
caller-owned tuple is mutated.

The P010 multiply primitive's exact full-product target width is respected.
The discarded high coefficients are dropped only at the mathematically
specified modulo-`z^70` boundary, not by narrowing the convolution target.

## 5. Changes and capability labels

| Capability | Status | Evidence |
|---|---|---|
| P008 evaluator equation and `z^70` truncation | **IMPLEMENTED** | P008 Eq. (40), P021 locator convention, classical decoder oracle checks |
| Bounded full-product computation and modulo result | **IMPLEMENTED** | New P022 API and independent polynomial oracle |
| Input-preserving target-XOR semantics | **IMPLEMENTED** | Source tuples retained; zero/nonzero targets and repeated application tested |
| Full convolution scratch cleanup | **IMPLEMENTED** | Recomputed full product clears exact-width scratch; test inspects both primitive calls |
| P020 zero-syndrome isolation | **IMPLEMENTED** | Zero tuple and terminal result rejected; zero terminal regression tested |
| Gate-level uncomputation, complete decoder, verifier compatibility | **NOT IMPLEMENTED** | Outside P022 evidence and scope |
| Official verifier compatibility | **BLOCKED** | Official executable interface and verifier evidence remain unavailable |

P022 files created:

- `src/dqi_decoder/error_evaluator.py`
- `tests/dqi_decoder/test_error_evaluator.py`
- `docs/research/DQI_P022_ERROR_EVALUATOR_POLYNOMIAL_REPORT.md`

No existing tracked source, test, or documentation file was modified for
P022. No dependency or quantum SDK was added.

## 6. Independent correctness tests

The test-local GF(2^12) oracle uses carryless integer multiplication and
explicit reduction modulo `0x1053`, then performs polynomial convolution
without calling production field, polynomial, or evaluator functions. It
calculates the complete product and independently selects/pads its first
70 coefficients.

The P022 test module contains **17 test methods**. It covers independent
evaluator vectors; coefficients on both sides of the degree-70 cut;
low-first order and constant-term convention; maximum syndrome and locator
widths; degree-35 locator; exact target width; source preservation; XOR
accumulation from zero and nonzero targets; repeated calls; full scratch
cleanup; invalid syndrome and locator inputs; zero-syndrome isolation;
impossible-zero-output detection; and the P020/P021 integration path.

### Exact test domains

| Domain | Field size | States / vectors | Coverage |
|---|---:|---:|---|
| Bounded GF(4) subfield of GF(2^12) | 4 | 192 states: all 3 nonzero syndrome scalars, all 4 locator coefficients in `Lambda=(1,b)`, and all 16 two-coefficient targets; remaining locator/target slots zero | Exhaustive over this explicitly bounded low-degree domain; not exhaustive over GF(4) polynomials of arbitrary degree or the full DQI input space |
| GF(2^12) evaluator vectors | 4096 | 14 successful deterministic input/target call cases in dedicated tests, including maximum-width and P021-derived cases | Sampled, not exhaustive; vectors are fixed literals or generated by the documented index formulas in the test |
| Invalid and zero-terminal cases | 4096 | Exact-width, wrong-type, invalid-element, padded-zero, and terminal cases from the test table | Deterministic rejection tests, not field-wide enumeration |

The GF(4) embedding is test-local: `beta=alpha^1365`, with the oracle
checking `beta^2=beta+1`; it maps GF(4) elements to
`(0, 1, beta, beta+1)`. The exhaustive GF(4) test varies only a scalar
syndrome, a degree-at-most-one normalized locator, and the first two target
coefficients. The separate GF(2^12) tests include a degree-35 locator and
the degree-69/70 truncation boundary.

No claim of exhaustive coverage over GF(2^12), all degree-69 syndromes, all
locators, or all bounded errors is made.

## 7. Reproduced test results

All commands passed with zero failures, errors, or skips.

| Scope | Command selector | Result |
|---|---|---:|
| P022 evaluator | `test_error_evaluator.py` | 17 tests; 0.201 s |
| P021 locator | `test_locator_polynomial.py` | 14 tests; 8.848 s |
| P020 zero-syndrome / P018 controller | `test_iterative_eea.py` | 10 tests; 9.453 s |
| P016/P013 EEA | `test_reversible_eea.py` | 9 tests; 30.552 s |
| P015/P012 division | `test_reversible_division.py` | 10 tests; 11.025 s |
| P011 evaluation | `test_reversible_evaluation.py` | 7 tests; 0.887 s |
| P010 polynomial arithmetic | `test_reversible_polynomial.py` | 6 tests; 0.161 s |
| P009 field primitives | `test_reversible_primitives.py` | 9 tests; 0.104 s |
| Classical field | `test_field.py` | 12 tests; 0.689 s |
| Classical polynomial | `test_polynomial.py` | 7 tests; 0.001 s |
| Classical syndrome | `test_syndrome.py` | 5 tests; 2.536 s |
| Classical decoder | `test_decoder.py` | 13 tests; 9.629 s |
| Full DQI package | `PYTHONPATH=src python -m unittest discover -s tests/dqi_decoder -v` | 119 tests; 52.195 s |

Each focused selector used:
`PYTHONPATH=src python -m unittest discover -s tests/dqi_decoder -p '<selector>' -v`.
The classical field, polynomial, syndrome, and decoder commands were run
individually and chained in that order. The full suite includes the P022,
P021, P020/P018, P016/P013, P015/P012, P011, P010, P009, and classical
regressions.

Static checks passed:

- `PYTHONPYCACHEPREFIX=/tmp/p022-pycache python -m py_compile src/dqi_decoder/error_evaluator.py tests/dqi_decoder/test_error_evaluator.py`
- `git diff --check`

No warnings were reported by these runs.

## 8. Failure, limitation, and readiness disclosure

The P022 implementation verifies a classical register relation. The
compute/recompute scratch check is not a gate decomposition and does not
prove that a quantum circuit preserves phases or coherently clears its
workspace. The operation has not been tested against an official verifier.

The P008 full decoder remains incomplete in this repository. Root finding,
Forney error magnitudes, phase correction, paper-specific shared-array EEA
scheduling, complete workspace cleanup, and official wire serialization
remain out of scope or unresolved. P020's zero-syndrome path produces a
distinct no-error terminal with no evaluator; P021's locator API and
semantics were not changed.

**P008 readiness remains PARTIAL.** P022 establishes the evaluator
polynomial step on its bounded classical input contract; it does not
certify P008 end-to-end readiness.

## 9. Repository preservation

| Item | Final observation |
|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` |
| Branch | `feat/dqi-decoder` |
| HEAD | `a93ba81850d9a017297f65d254527732b0112fa3` |
| Staged paths | None |
| Existing tracked modifications | `src/dqi_decoder/iterative_eea.py` and `tests/dqi_decoder/test_iterative_eea.py`; both predate P022 and remain unchanged |
| Existing untracked work | P020/P021 reports and code/tests, Python caches, and `src/invsqrt_opt/`; preserved |
| README SHA-256 | `6fc9e83d0fb74d8f163fbd1c0fb0d0da246bd33e218e86ee56bd78ec15379027` |

No files were staged, committed, pushed, deleted, cleaned, or overwritten.
No branch or Git history operation was performed. No P023 work was started.
