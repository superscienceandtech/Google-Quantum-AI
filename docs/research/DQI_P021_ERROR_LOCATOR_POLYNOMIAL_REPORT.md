# DQI-P021 — Reversible Error-Locator Polynomial Construction

## 1. Execution summary

**P021 status: PASS for the bounded classical register-model locator
construction and its tested domain.** This does not establish a quantum
circuit, gate-level reversibility, complete DQI decoder, official verifier
compatibility, or competition readiness.

The mathematical mapping is established for the repository's declared
nonzero-syndrome convention: with EEA initialized on `(z^70, S)`, the final
`t1` Bézout coefficient is the unnormalized locator candidate. Scaling it
to constant term one gives the paper's normalized locator convention.
Zero syndrome is kept separate and has no locator in this API.

## 2. Evidence reviewed

The audit inspected the live contents of:

- `docs/research/DQI_P008_REVERSIBLE_DECODER_SPECIFICATION.md`
- `docs/research/DQI_P019_INDEPENDENT_ITERATIVE_EEA_AUDIT_REPORT.md`
- `docs/research/DQI_P020_ZERO_SYNDROME_HANDLING_REPORT.md`
- `docs/research/DQI_P014_EEA_STATE_CAPACITY_AND_ITERATION_CONTRACT.md`
- `docs/research/DQI_P017_ITERATIVE_EEA_STATE_CLOSURE_AND_COMPOSITION_FEASIBILITY.md`
- `docs/research/DQI_P018_BOUNDED_ITERATIVE_REVERSIBLE_EEA_CONTROLLER_REPORT.md`
- `docs/research/DQI_P006_CLASSICAL_DECODER_IMPLEMENTATION_REPORT.md`
- `docs/research/DQI_P007_INDEPENDENT_CORRECTNESS_AUDIT.md`
- `src/dqi_decoder/iterative_eea.py`
- `src/dqi_decoder/reversible_eea.py`
- `src/dqi_decoder/reversible_polynomial.py`
- `src/dqi_decoder/reversible_evaluation.py`
- `src/dqi_decoder/reversible_division.py`
- `src/dqi_decoder/decoder.py`
- Related field, polynomial, syndrome, EEA, and decoder tests.

P014 and P017 correctly identified an earlier proof obligation: capacities
alone do not select a terminal coefficient or normalization. The later
P008/P006/P007 evidence resolves that question for this implementation:
P008's cited primary-paper convention gives the key equation and locator
factor definition; P006 implements that convention; P007 independently
audits the mapping and its tests. The derivation below ties that convention
to P018's actual final EEA state rather than treating an arbitrary Bézout
coefficient as a locator.

## 3. Mathematical definition and EEA-to-locator mapping

The P008 paper-backed convention records:

- `S(z) = sum_(j=0)^69 s_j z^j`, in low-degree-first coefficient order.
- The key equation `sigma(z) S(z) ≡ Omega(z) (mod z^70)`.
- EEA on `z^70` and `S(z)`, stopping when the current remainder degree is
  strictly below `ell=35`.
- The locator is proportional to
  `product_(j:e_j != 0)(1 - alpha^j z)`.
- P006 documents the normalization to constant term one; in characteristic
  two each factor has low-first coefficients `(1, alpha^j)`.

The P018 controller uses the standard initialized state:

```text
(r0, r1, s0, s1, t0, t1) = (z^70, S, 1, 0, 0, 1)
r_i = s_i*z^70 + t_i*S
```

At termination, `deg(r1) < 35`, and the invariant gives
`t1*S ≡ r1 (mod z^70)`. Therefore the P008 key-equation pair is
proportional to `(t1, r1)`. The locator mapping is the final `t1`, not `s1`
or an unspecified Bézout coefficient. P006's `_key_equation` follows the
same initialization and normalizes its current coefficient by its nonzero
constant coefficient.

The factor definition fixes the normalized constant coefficient at one.
For promised error vectors of weight at most 35, the product has degree at
most 35 and occupies at most 36 coefficient slots. The local EEA result
keeps that fixed width, including any padded high zero coefficients. The
implementation rejects a zero constant coefficient and a locator coefficient
outside the radius rather than assigning a value to an undefined
normalization.

### Evidence classification

| Claim | Evidence class |
|---|---|
| Key equation, syndrome polynomial, EEA operand order, and strict degree threshold | Mathematically established by the P008 specification's cited primary-paper equations/prose |
| Locator factor convention and constant-term-one normalization | Primary-paper convention recorded and traced in P006/P007; classical decoder implements it |
| Final `t1` maps to the unnormalized locator | Derived from the standard EEA Bézout invariant and the P018 initialization; checked against independent locator vectors |
| 36-slot locator target and degree-at-most-35 bound | Derived from `ell=35`, standard initialized EEA capacities, and factor-product degree |
| All possible promised inputs and quantum behavior | Not established by these tests; see limitations |

## 4. Polynomial, field, and register convention

- Field: GF(2^12), polynomial-basis integer encoding, modulus `0x1053`;
  field values are integers from `0` through `4095`.
- Polynomial tuple index `k` stores the coefficient of `z^k` (low-degree
  first).
- EEA state widths are `(r0,r1,s0,s1,t0,t1) = (71,70,35,35,36,36)`
  coefficient slots for the P008-shaped bounded controller.
- The locator target has exactly 36 coefficients. Its returned tuple is
  fixed-width and is not trimmed.
- An all-zero syndrome is represented by a zero-valued fixed-width tuple,
  but P020 turns that into `ZeroSyndromeTerminal`; no EEA coefficient or
  locator is fabricated for it.

## 5. Implementation and public API

Created `src/dqi_decoder/locator_polynomial.py`:

```python
LOCATOR_REGISTER_WIDTH: int

xor_accumulate_error_locator(
    eea_result: BoundedEEAResult | ZeroSyndromeTerminal,
    target: PolynomialRegister,
) -> tuple[BoundedEEAResult, PolynomialRegister]
```

For a supported nonzero result, the relation is:

```text
|EEA result>|T_locator>
  -> |EEA result>|T_locator XOR normalized_locator(EEA result)>
```

The implementation validates exact target width and field values, the
standard EEA initialization and capacities, the 35-round trace and its
cleanup/continuity flags, terminal threshold and reason, the final Bézout
invariant, locator degree, and nonzero constant coefficient. The source
EEA result is returned unchanged. A P020 zero terminal raises an explicit
`ValueError` explaining that it has no locator.

Normalization scratch is computed using the P009 inverse and multiply
XOR-accumulation relations. The normalized polynomial is XOR-added into the
target. The product and inverse scratch are then recomputed into their
existing scratch registers and checked to return to zero. This is a
classical register-model compute/use/uncompute check, not a gate-level proof.

## 6. Source changes and capability labels

| Capability | Status | Evidence |
|---|---|---|
| Bounded nonzero-syndrome EEA-to-locator mapping | **IMPLEMENTED** | `locator_polynomial.py`; independent sparse-error locator vectors |
| Fixed 36-coefficient locator target and degree bound | **IMPLEMENTED** | Exact width validation and degree-35 test |
| Input-preserving target-XOR semantics | **IMPLEMENTED** | Immutable EEA result returned unchanged; zero and preinitialized targets tested |
| Normalization and scratch cleanup | **IMPLEMENTED** | P009 inverse/multiply reused; instrumented inverse/product scratch clear tests |
| P020 zero-syndrome terminal isolation | **IMPLEMENTED** | Explicit rejection and P020 iterative regression |
| Quantum gate decomposition, circuit-level uncomputation, complete decoder | **NOT IMPLEMENTED** | Outside P021 scope |
| Official verifier compatibility | **BLOCKED** | Official executable interface and verifier evidence unavailable |

Files created:

- `src/dqi_decoder/locator_polynomial.py`
- `tests/dqi_decoder/test_locator_polynomial.py`
- `docs/research/DQI_P021_ERROR_LOCATOR_POLYNOMIAL_REPORT.md`

No existing source or test files were modified for P021.

## 7. Independent oracle and test coverage

The test-local oracle does not call production field, polynomial, decoder,
EEA-to-locator, or locator functions. It independently implements carryless
field multiplication and reduction modulo `0x1053`; derives syndromes
directly from chosen error positions and magnitudes; and constructs the
reference locator by multiplying `(1, alpha^j)` factors in low-degree-first
order. It compares the normalized fixed-width production output against
that independent factor product.

P021 focused coverage:

- **14 test methods**, including **5 explicit subtest cases** (weights 1, 2,
  and 35; target widths 35 and 37).
- Seven distinct deterministic nonzero error/syndrome vectors are used
  across independent locator and contract checks; weights include 1, 2, 3,
  and 35. A separate zero-syndrome terminal case is tested.
- Coverage is deterministic and sampled, **not exhaustive** over the
  4096-element field, all 70-symbol syndromes, or all bounded errors.
- Tests cover independent locator vectors; EEA mapping; coefficient order;
  degree 35; exact target width; source preservation; XOR accumulation for
  zero and nonzero targets; repeated application; product/inverse scratch
  cleanup; invalid EEA states/bounds; and zero-syndrome isolation.

| Test domain | Field size | States | Coverage | Exclusions |
|---|---:|---:|---|---|
| Sparse valid errors used for locator-vector and contract checks | 4096 | 7 distinct deterministic nonzero error/syndrome pairs (weights 1, 2, 3, 35) | Sampled; not exhaustive | Other GF(2^12) values, positions, magnitudes, and syndromes |
| P020 zero terminal | 4096 | 1 all-zero 70-symbol syndrome | Single deterministic case | No locator is defined or produced |

The P021 suite's exact command and reproduced result:

```text
PYTHONPATH=src python -m unittest discover -s tests/dqi_decoder -p 'test_locator_polynomial.py' -v
14 tests, 5 subtest cases, 0 failures, 0 errors; 5.629 s
```

## 8. Regression and static validation results

All commands below passed:

| Scope | Command selector | Result |
|---|---|---:|
| P020/P018 iterative EEA | `test_iterative_eea.py` | 10 tests, 10.032 s |
| P016/P013 reversible EEA | `test_reversible_eea.py` | 9 tests, 32.215 s |
| P015/P012 polynomial division | `test_reversible_division.py` | 10 tests, 11.463 s |
| P011 polynomial evaluation | `test_reversible_evaluation.py` | 7 tests, 0.930 s |
| P010 polynomial arithmetic | `test_reversible_polynomial.py` | 6 tests, 0.143 s |
| P009 reversible primitives | `test_reversible_primitives.py` | 9 tests, 0.121 s |
| Classical field | `test_field.py` | 12 tests, 0.726 s |
| Classical polynomial | `test_polynomial.py` | 7 tests, 0.001 s |
| Classical syndrome | `test_syndrome.py` | 5 tests, 2.539 s |
| Classical decoder | `test_decoder.py` | 13 tests, 9.745 s |
| Full DQI suite | `PYTHONPATH=src python -m unittest discover -s tests/dqi_decoder -v` | 102 tests, 0 failures, 0 errors; 58.123 s |
| Full-suite subtest-counting rerun | Same DQI suite via a `unittest.TextTestResult` subclass counting `addSubTest` calls | 102 tests, 5,619 subtests, 0 failures, 0 errors, 0 skipped; 52.437 s |

Each focused command used:
`PYTHONPATH=src python -m unittest discover -s tests/dqi_decoder -p '<file>' -v`.
The standard verbose test runner does not print aggregate subtest counts;
the additional full-suite run counted each `addSubTest` callback and found
5,619 subtests, including P021's five explicit subcases.

Static checks passed:

- `PYTHONPYCACHEPREFIX=/tmp/p021-pycache python -m py_compile src/dqi_decoder/locator_polynomial.py tests/dqi_decoder/test_locator_polynomial.py`
- `git diff --check`

No warning or failure was reported by the recorded commands.

## 9. Zero-syndrome interaction and limitations

P020 remains the distinct no-error terminal path. Locator construction
accepts only a nonzero `BoundedEEAResult`; a `ZeroSyndromeTerminal` is
rejected before any locator normalization or EEA transition. This preserves
the declared zero-syndrome result and avoids interpreting an undefined
coefficient as a zero locator.

The API validates that an EEA result is a structurally consistent bounded
state and satisfies its final Bézout relation. It does **not** independently
prove that an arbitrary caller-supplied syndrome lies in the promised
weight-35 syndrome set. For an arbitrary non-promised syndrome that happens
to yield a bounded, nonzero-constant EEA coefficient, the function returns
the normalized key-equation coefficient; interpreting that as a physical
error locator remains outside the validated promise. The independent tests
derive valid syndrome vectors from known sparse error vectors.

No evaluator polynomial, root search, error magnitude, phase correction,
official wire/register serialization, full EEA circuit architecture, or
end-to-end workspace cleanup is implemented here.

## 10. P008 readiness impact and next work

P021 closes the classical locator-construction gap for the standard
P018-shaped nonzero EEA result on the tested model. P008 overall readiness
remains **PARTIAL**: the P019/P020 findings about complete P008 composition,
the paper's shared-array schedule, gate-level reversibility and cleanup,
official interface/verifier evidence, and later decoder stages remain open.

Recommended next work may separately specify and validate the evaluator,
root-finding, and later decoder stages against the same primary convention;
then prove their composed register and cleanup contracts before any circuit
or official-compatibility claim. P021 does not start or authorize P022.
