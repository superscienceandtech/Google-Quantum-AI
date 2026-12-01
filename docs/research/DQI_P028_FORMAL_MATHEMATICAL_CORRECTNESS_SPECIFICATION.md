# DQI-P028 — Formal Mathematical Correctness Specification

## 1. Executive summary

P028 specifies the mathematical claims and proof obligations for the bounded
classical DQI syndrome decoder. It compares the DQI convention in the
versioned primary reference with the live P020–P027 implementation and the
independent evidence recorded in P026 and P027.

The main mathematical results are conditional and classical:

- The GF(2^12) polynomial-basis representation is valid when the specified
  degree-12 modulus is irreducible; direct Rabin-criterion residues are
  recorded below.
- The syndrome map and the locator/evaluator/magnitude identities follow
  from the paper's stated conventions. In particular, the magnitude formula
  has no extra position-dependent factor under those conventions.
- Given the stated minimum distance 71, two error vectors of weight at most
  35 with the same syndrome must be identical.
- A zero syndrome implies zero error only under the same weight-at-most-35
  promise.

These mathematical arguments do **not** prove that every live Python
implementation path realizes the specified mathematics. The P026/P027
evidence tests finite reduced-field domains and selected GF(2^12) vectors;
it does not exhaust the production decoder domain. No proof assistant or
SMT solver is available/configured in this checkout. Accordingly, the
end-to-end production implementation remains **PARTIAL** assurance.

P028 creates only this specification. It does not change production code or
earlier reports, and does not establish a quantum circuit, gate-level
reversibility, official verifier compatibility, hardware execution, or
P008 readiness.

## 2. Scope, baseline, and evidence categories

### 2.1 Repository baseline

| Item | Observed |
|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` |
| Branch | `feat/dqi-decoder` |
| HEAD | `a93ba81850d9a017297f65d254527732b0112fa3` |
| Staged changes | None |
| Pre-existing tracked modifications | `src/dqi_decoder/iterative_eea.py`; `tests/dqi_decoder/test_iterative_eea.py` |
| Pre-existing untracked work | P020–P027 reports, P020–P027 modules/tests, Python caches, and `src/invsqrt_opt/` |

The P020–P027/unrelated changes above predated P028 and were not altered.
Branch and HEAD were checked again at completion.

### 2.2 Evidence labels

These labels apply to the particular claim in the row, not to the quality of
the implementation generally.

| Label | Meaning |
|---|---|
| **PROVEN** | A mathematical derivation is supplied here, with every premise stated. This is a paper proof, not a proof-assistant certificate. |
| **TEST-SUPPORTED** | The source behavior agrees with an independent oracle on the stated finite or sampled cases; no universal implementation theorem follows. |
| **PARTIAL** | Some components have mathematical derivations or test evidence, but an essential implementation-correspondence or domain-wide proof obligation remains. |
| **BLOCKED** | The claim requires missing primary contract, artifacts, tooling, or authorization. |

The primary source inspected was Rubin et al., *Leveraging verifiable
structure in quantum circuits to find more efficient compilations with
agentic AI*, arXiv:2610.23832v2, §III.2.1–III.2.2, especially Eqs. (39) and
(40). P008 transcribes the DQI conventions from those sections. Source
locations in this repository are named explicitly below. The paper describes
the intended algorithm; it is not a formal proof of this repository's Python
implementation.

## 3. Mathematical definitions and repository correspondence

### 3.1 Field and position conventions

Let

```text
F = GF(2)[a] / (a^12 + a^6 + a^4 + a + 1)
```

with the little-endian polynomial basis `(1, a, ..., a^11)`. A field element
is therefore the 12-bit coefficient vector encoded as an integer from 0
through 4095. The primary paper specifies this basis and the degree-12
polynomial in §III.2.2, Eq. (39). The live representation is in
`src/dqi_decoder/field.py`: `FIELD_MODULUS_POLYNOMIAL`, `validate_element`,
`add`, `multiply` (line 32), `power`, and `inverse` (line 70). Addition is
bitwise XOR; multiplication is carryless multiplication reduced modulo the
polynomial; `inverse(0)` raises rather than defining a field inverse.

The polynomial `f(X)=X^12+X^6+X^4+X+1` is irreducible by Rabin's criterion
for degree 12: `X^(2^12) = X mod f`, and the gcds for prime divisors 2 and
3 of 12 are respectively

```text
gcd(X^(2^6) - X, f) = 1
gcd(X^(2^4) - X, f) = 1.
```

Independent GF(2)[X] arithmetic gives `X^(2^12) mod f = 0x2`,
`X^(2^6) mod f = 0xc6`, and `X^(2^4) mod f = 0x530`; both gcds are 1.
This proves irreducibility by the cited criterion, conditional only on those
finite polynomial calculations. It is not a proof certificate emitted by a
formal tool.

The evaluation element is `a=0b10`. Since `4095 = 3*5*7*13`, direct
polynomial-modulus calculations give `a^4095=1`, while
`a^(4095/p)` is not 1 for each prime divisor `p`:

| Exponent | Residue |
|---|---:|
| 4095 | `0x001` |
| 1365 | `0x046` |
| 819 | `0xc8e` |
| 585 | `0x3a9` |
| 315 | `0xa85` |

Thus `a` has order 4095 and enumerates every nonzero field element. P023
searches the position domain `j=0,...,4094` in the order `a^(-j)`; its source
is `src/dqi_decoder/error_locations.py`, `evaluate_error_locations`
(line 53).

### 3.2 Syndrome definition

For `e=(e_0,...,e_4094) in F^4095`, the paper's Eq. (39) defines

```text
s_i = sum_(j=0)^4094 e_j a^((i+1)j), i=0,...,69
S(z) = sum_(i=0)^69 s_i z^i.
```

Both sequences are low-index first: syndrome tuple slot `i` is coefficient
of `z^i` in `S`. The exponent starts at `i+1`, not `i`; the evaluation
points for the error vector are `a^j`. This is a polynomial representation
of the 70-symbol syndrome, not a reciprocal representation. The dimensions
and executable definition are in `src/dqi_decoder/syndrome.py`:
`DQI_ERROR_SYMBOL_COUNT` and `DQI_SYNDROME_COUNT` (lines 7–8), and
`compute_dqi_syndrome` (line 12).

### 3.3 Locator, evaluator, and magnitude definitions

For a nonzero error at each position in support `E`, the normalized locator
is

```text
Lambda(z) = product_(j in E) (1 - a^j z),  Lambda(0)=1.
```

The coefficient order is low-degree first; trailing zeroes in the fixed
register do not affect the mathematical degree. This factor convention is
stated in the primary reference's §III.2.2 and P008. The live P021
representation is 36 slots; `xor_accumulate_error_locator` in
`src/dqi_decoder/locator_polynomial.py` (line 137) scales the final EEA
`t1` coefficient to constant term one.

The paper's key equation is

```text
Lambda(z) S(z) = Omega(z) mod z^70.
```

P022 implements exactly `Omega=(S*Lambda) mod z^70`, retaining coefficients
0 through 69, in a 70-slot register. See
`src/dqi_decoder/error_evaluator.py`,
`EVALUATOR_TRUNCATION_EXPONENT` (line 13) and
`xor_accumulate_error_evaluator` (line 77). The zero-syndrome mathematical
special case in the paper is `Lambda=1`, `Omega=0`; P020 represents it as a
separate terminal with no EEA state. Do not feed that terminal into ordinary
P021–P024 processing.

For a simple root at position `j`, the magnitude convention is

```text
e_j = Omega(a^(-j)) / Lambda'(a^(-j)).
```

This is the convention supported by the syndrome exponents, locator
factors, and evaluator truncation above. In characteristic two, the formal
derivative is

```text
Lambda'(z) = sum_(k odd) lambda_k z^(k-1).
```

No additional `a^j`, reciprocal, sign, or normalization factor is needed.
The derivative definition appears in `src/dqi_decoder/polynomial.py`,
`formal_derivative` (line 103); magnitude processing is
`src/dqi_decoder/error_magnitudes.py`, `recover_error_magnitudes` (line
101). Magnitudes are direct elements of `F`, mapped to their zero-based
positions.

## 4. Theorems and proof obligations

### THEOREM-028-01 — Field representation is GF(2^12)

**Statement.** The quotient by `f(X)=X^12+X^6+X^4+X+1` is a field with 4096
elements. The chosen element `a=X mod f` has multiplicative order 4095.

**Assumptions.** Polynomial arithmetic is over GF(2); the Rabin criterion
and elementary finite-field order criterion apply.

**Proof/evidence.** The Rabin residues and gcds in §3.1 establish
irreducibility. The four nonidentity order residues and `a^4095=1` establish
order 4095. This proves the mathematical field and enumeration claims.

**Production correspondence.** `field.py`'s shift/XOR multiplication loop is
consistent with polynomial multiplication and reduction; P026 independently
tested selected arithmetic and the full alpha cycle, not all `4096^2`
operand pairs. The residue derivation is independent of production helpers,
but no proof assistant links those derivations to every branch of the Python
loop.

**Classification.** Mathematical field/order claim: **PROVEN**. Production
function correspondence: **TEST-SUPPORTED**.

**Dependencies / remaining obligation.** A machine-checked proof or
exhaustive operand-pair comparison would strengthen the implementation
correspondence; the quotient-field result itself does not prove Python
execution behavior.

### THEOREM-028-02 — Syndrome computation matches the DQI linear map

**Statement.** Under the field and indexing conventions of §3,
`compute_dqi_syndrome(e)[i]` equals
`sum_j e_j a^((i+1)j)` for all 4095-element vectors `e` and all `i` from 0
through 69.

**Proof.** For fixed `i`, set `q=a^(i+1)`. Horner's recurrence over the
reversed tuple begins at zero and, after processing `e_4094,...,e_0`,
returns `e_0 + q e_1 + ... + q^4094 e_4094`. This is the stated sum. The
loop selects one such `q` for each output index.

**Production correspondence.** The implementation visibly uses this
Horner recurrence and validates all 4095 field symbols. P026/P027
independently generated and compared finite examples; they do not prove
every production execution.

**Classification.** Algebraic algorithm under exact field operations:
**PROVEN**. Correspondence to the live code plus production field helpers:
**TEST-SUPPORTED**.

**Dependencies / remaining obligation.** The production field-operation
correspondence in THEOREM-028-01 must be proved or independently established
for a fully formal implementation result.

### THEOREM-028-03 — Locator/evaluator satisfy the key equation for a promised error

**Statement.** If `e` has `t<=35` nonzero symbols, then the locator and
evaluator defined in §3 satisfy `Lambda(0)=1`, `deg Lambda=t`, and
`Lambda*S = Omega mod z^70` with `deg Omega<t`.

**Proof.** Write `X_j=a^j` and
`S(z)=sum_(j in E) e_j X_j sum_(i=0)^69 (X_j z)^i`. Let
`Lambda_j(z)=product_(k in E,k!=j)(1-X_k z)`. Since
`Lambda=(1-X_j z)Lambda_j`,

```text
Lambda(z) S(z)
 = sum_(j in E) e_j X_j Lambda_j(z) (1-(X_j z)^70).
```

The second term in each summand is divisible by `z^70`. Thus the remainder
modulo `z^70` is
`Omega(z)=sum_(j in E)e_j X_j Lambda_j(z)`, which has degree at most `t-1`.
All `X_j` are distinct because `a` has order 4095, and nonzero `e_j`
therefore give a degree-`t` product locator.

**Production correspondence.** P022's direct convolution and coefficient
truncation implement the stated evaluator expression. P026 checks
independent convolution, including the degree-69/70 boundary. P021's EEA
path verifies Bézout-state invariants and normalizes `t1`, but the repository
does not contain a formal proof that the thresholded EEA returns the
unique/minimal locator for every promised syndrome.

**Classification.** Polynomial identity: **PROVEN**. P021 EEA-to-locator
correspondence over all promised inputs: **PARTIAL** (sampled evidence and
runtime invariants; universal mathematical correspondence is not formally
proved).

**Dependencies / remaining obligation.** Prove that the exact P018
transition schedule and stopping rule select a coefficient proportional to
the true locator for every weight-at-most-35 syndrome.

### THEOREM-028-04 — The P022 evaluator yields exact Forney magnitudes

**Statement.** Under THEOREM-028-03's assumptions, for every `j in E`,
`Omega(a^(-j))/Lambda'(a^(-j)) = e_j`, and the denominator is nonzero.

**Proof.** At `z=X_j^(-1)`, all terms in
`Omega(z)=sum_k e_k X_k Lambda_k(z)` vanish for `k!=j`, because
`Lambda_k` contains `(1-X_j z)`. The surviving term is
`e_j X_j Lambda_j(X_j^(-1))`. Differentiating
`Lambda=(1-X_j z)Lambda_j` and evaluating at that root gives
`Lambda'(X_j^(-1))=-X_j Lambda_j(X_j^(-1))`. In characteristic two,
`-u=u`, so numerator and denominator differ by exactly the factor `e_j`.
The denominator is nonzero: `X_j != 0` and every factor in `Lambda_j` is
nonzero at `X_j^(-1)` because the `X_k` are distinct. This also establishes
that these are simple roots and that no extra power of `a` is present.

**Production correspondence.** P024 validates the P022 product, evaluates
the derivative and numerator at `a^(-j)`, divides in GF(2^12), and rejects
zero denominators/magnitudes. P026's oracle checks selected vectors; it does
not exhaust all weight-at-most-35 patterns.

**Classification.** Formula under the stated conventions: **PROVEN**.
Live P024 implementation for every promised syndrome: **PARTIAL**.

**Dependencies / remaining obligation.** The universal P021/P022
implementation correspondence and the field implementation correspondence
remain prerequisites for an implementation-level theorem.

### THEOREM-028-05 — P023 root search is complete for normalized locators

**Statement.** For a nonzero normalized locator of degree at most 35 that
factors into distinct factors `(1-a^j z)` with positions in
`0,...,4094`, the set of its roots among `a^(-j)` is exactly that position
set.

**Proof.** At its own position each factor evaluates to zero. Since `a` has
order 4095, all 4095 points are distinct and exhaust `F*`. A degree-`t`
nonzero polynomial has at most `t` roots over a field. Therefore a
degree-`t` locator with its `t` distinct prescribed roots has no additional
roots, and a complete scan returns exactly those positions.

**Production correspondence.** P023 scans every point, checks the locator
at `a^(-j)`, and rejects an incomplete root count. P026 checks positions at
the domain boundaries and repeated/incomplete-root cases.

**Classification.** Mathematical claim: **PROVEN**. P023 implementation
correspondence over all locator registers: **TEST-SUPPORTED**, not formally
verified.

**Dependencies / remaining obligation.** The proof assumes a correctly
implemented field evaluator and inverse powers; the implementation-level
claim inherits THEOREM-028-01's correspondence obligation.

### THEOREM-028-06 — Syndrome uniquely identifies a promised error pattern

**Statement.** If `e` and `e'` each have Hamming weight at most 35 and their
syndromes are equal, then `e=e'`, assuming the DQI dual code has minimum
distance 71.

**Proof.** The syndrome map is `B^T`; equality gives
`B^T(e-e')=0`, so `e-e'` is a codeword of `ker(B^T)=C^perp`. Its support is
contained in the union of the supports of `e` and `e'`, hence its weight is
at most 70. A nonzero codeword of a code of minimum distance 71 has weight
at least 71. Therefore `e-e'=0`.

**Evidence/assumption.** The primary reference §III.2.1 states that the
dual code has parameters `[m,m-n,n+1]` and minimum distance `n+1`; §III.2.2,
Eq. (39), fixes `m=4095`, `n=70`, hence distance 71. This proof is
conditional on that code construction and distance statement; this phase
does not independently derive the dual Reed–Solomon minimum distance from
first principles.

**Classification.** **PROVEN**, conditional on the cited DQI code-distance
premise.

**Dependencies / remaining obligation.** None for the conditional
uniqueness result. An independently formalized Reed–Solomon dual-code
construction would discharge the external premise rather than merely cite
it.

### THEOREM-028-07 — Zero syndrome is no error only on the promised domain

**Statement.** If `wt(e)<=35` and `B^T e=0`, then `e=0`, assuming minimum
distance 71 for `ker(B^T)`.

**Proof.** `B^T e=0` makes `e` a codeword of the dual code. If nonzero its
weight would be at least 71, contradicting `wt(e)<=35`. Thus `e=0`.

**Boundary.** Without the weight promise, zero syndrome can represent a
nonzero codeword in `ker(B^T)`. Therefore “zero syndrome means no error” is
not an unconditional property of arbitrary 4095-symbol input patterns.
The paper describes `Lambda=1, Omega=0` for the no-error case; P020 returns
a distinct `ZeroSyndromeTerminal` rather than constructing those ordinary
polynomial registers.

**Classification.** **PROVEN**, conditional on the code-distance premise
and the promised weight bound. P020's handling of the all-zero 70-tuple is
directly observable and test-supported; the source convention does not
establish that every arbitrary caller input has a low-weight origin.

### THEOREM-028-08 — A reported decoded result reconstructs its syndrome

**Statement.** Any `FullDecodeResult` returned by the live
`decode_syndrome` with status `"decoded"` contains an error vector whose
recomputed syndrome equals the input syndrome.

**Proof from control flow.** The public implementation in
`src/dqi_decoder/full_decoder.py`, `decode_syndrome` (line 87), constructs
the error vector from the position/magnitude pairs and calls
`compute_dqi_syndrome`. If the recomputed tuple differs from the validated
input tuple, it returns `"verification_failure"` before the final
`"decoded"` result is constructed. Thus the stated implication follows from
the inspected sequential code path, assuming the called functions return
normally and their values are not concurrently mutated. Inputs are
converted to immutable tuples before processing.

**Limits.** This is a source-level control-flow argument, not a proof that
the field arithmetic or every upstream stage is correct. P026/P027
independently reconstructed syndromes on their finite tested samples.
Expected `TypeError`/`ValueError` exceptions are handled by status
boundaries, while unexpected defects may propagate; a propagated exception
does not return a decoded result.

**Classification.** Source-level implication: **PROVEN** for the inspected
function's ordinary execution path. Semantic correctness of every returned
vector relative to an original unknown pattern: **PARTIAL** and conditional
on the upstream component contracts.

### THEOREM-028-09 — Classical success does not imply a reversible circuit

**Statement.** None of the classical result/status behavior, passing
unit-tests, or mathematical theorems above proves that the complete
decoder is a reversible quantum operation with all scratch zero.

**Reason.** A reversible circuit must be a permutation over its complete
computational-basis domain, preserve the required syndrome/workspace
relation, handle off-promise states by a defined total circuit, and meet the
paper's phase behavior. The Python decoder returns a classical error vector
and may return statuses or raise exceptions; these are not quantum gates or
a reversible total map. P009–P018 and P020–P027 provide classical register
relations and bounded algorithm models, not a composed gate-level circuit
or full-domain reversibility proof. P008 also records unresolved verifier
wire serialization, off-promise semantics, phase mapping, and cleanup.

**Classification.** Absence of an implementation/certificate in the
inspected repository: **PROVEN by artifact inspection**, not a mathematical
claim that such a circuit cannot exist. Circuit correctness/readiness:
**BLOCKED**.

**Dependencies / remaining obligation.** Define the complete reversible
input/output contract, wire encoding, off-promise behavior, phase rule,
workspace lifecycle, and verifier constraints; then provide a circuit and
independent basis-state/circuit verification.

## 5. Implementation-correspondence and reversibility matrix

| Stage | Mathematical fact | Live repository behavior | Assurance and principal open proof |
|---|---|---|---|
| GF(2^12) | Quotient field and primitive element established as in §3.1. | Polynomial-basis integer arithmetic; inverse rejects zero. | Math **PROVEN**; production loop correspondence **TEST-SUPPORTED**. |
| Syndrome | Eq. (39), 70 coefficients, exponent origin `i+1`. | Horner evaluation for 4095 input symbols. | Algebra **PROVEN**; code correspondence **TEST-SUPPORTED**. |
| P020 EEA | Standard initialization `(z^70,S)` and stop when remainder degree `<35`. | Fixed-width 35-round controller, Bézout invariant checks, zero syndrome terminal. | EEA theorem for every promised input **PARTIAL**; no formal proof of termination-to-correct-locator correspondence. |
| P021 locator | Product of factors `(1-a^j z)`, normalized to one at zero. | Final `t1` coefficient normalized into 36 slots. | Product convention **PROVEN**; all-input EEA mapping **PARTIAL**. |
| P022 evaluator | `Omega=(S Lambda) mod z^70`, low 70 coefficients. | Full product scratch then low-window XOR accumulation. | Identity **PROVEN**; live function correspondence **TEST-SUPPORTED**. |
| P023 roots | Roots at `a^-j`; complete distinct roots identify positions. | Scan 4095 points; require root count equal degree. | Math **PROVEN** under locator factorization; implementation **TEST-SUPPORTED**. |
| P024 magnitudes | `Omega(a^-j)/Lambda'(a^-j)` with no extra factor. | Evaluate and invert derivative denominator; reject zero. | Formula **PROVEN**; implementation **TEST-SUPPORTED**. |
| P025 full decoder | Unique promised error by distance; exact reconstruction is a correctness check. | Sequential P020–P024, reconstruct and compare syndrome, expose a classical result. | Overall universal implementation assurance **PARTIAL**. |
| Reversible/circuit output | P008 specifies a quantum phase-correction operation and workspace cleanup. | No complete composed quantum circuit or official verifier adapter exists in these artifacts. | **BLOCKED**; cannot infer from classical correctness. |

The P009 reversible primitive helpers model target-XOR relations and
input-preserving tuples; their totalized inverse convention `inverse(0)=0`
is not a field inverse. That zero extension is a total classical
register-model convention only. It must not be used to claim a
multiplicative inverse at zero or to infer circuit-level semantics.

## 6. Prior independent evidence and exact limits

### 6.1 P026 and P027 evidence

P026 (`docs/research/DQI_P026_INDEPENDENT_END_TO_END_AUDIT_REPORT.md`)
contains a test-local arithmetic/oracle implementation for selected
GF(2^12) vectors. Its documented full DQI run covered 177 tests and 5,670
subtests, with no failures, errors, or skips. P027
(`docs/research/DQI_P027_ASSURANCE_GAP_CLOSURE_REPORT.md`) added:

- Exhaustive GF(8) arithmetic pair coverage: 64 operand pairs.
- All 1,079 seven-coordinate GF(8) error patterns of weight at most two,
  for that reduced model's four syndromes.
- Twelve deterministic GF(2^12) end-to-end vectors: two each at weights
  1, 2, 5, 20, 34, and 35.
- Representative weight-36, -37, and -40 patterns; all selected patterns
  failed closed. This is not a universal rejection theorem.
- Fault injection at pipeline boundaries and checking of no-partial-result
  and exception behavior.

P027 recorded 8 focused tests / 28 subtests, the P005–P026 regression with
177 tests / 5,670 subtests, and the complete DQI suite with 185 tests /
5,698 subtests; all had zero failures, errors, and skips. These are
historical results in P027's report, not reruns performed by P028.

The reduced GF(8) evidence exercises the algebraic shape of small-field
syndrome decoding and is exhaustive only for that selected model. It does
not establish the GF(2^12) primitive polynomial, 4095-position domain,
70-syndrome EEA capacity, production truncation behavior, or every
weight-at-most-35 production error pattern. The twelve production vectors
are deterministic samples, not exhaustive coverage.

### 6.2 Proof versus test boundary

| Claim | Evidence class |
|---|---|
| Code-distance uniqueness and zero-syndrome implications, conditional on `d=71` | Paper proof in THEOREM-028-06/07 |
| Syndrome formula and Horner identity, conditional on exact field operations | Paper proof in THEOREM-028-02 |
| Locator/evaluator/magnitude identities from the declared conventions | Paper proofs in THEOREM-028-03/04 |
| Actual P020–P025 implementation satisfies those identities for all legal inputs | Not proved; **PARTIAL** |
| P026/P027 finite oracle comparisons | **TEST-SUPPORTED**, with domains and counts above |
| Every weight-36-origin syndrome must reject | False as a general syndrome-only requirement; an out-of-radius source may share its syndrome with an in-radius pattern |
| Quantum circuit, reversibility, official compatibility, hardware behavior | Not demonstrated; **BLOCKED** |

## 7. Formal-methods tooling assessment and proof plan

The following tools were checked in the execution environment and were
unavailable: Coq (`coqc`), Lean (`lean`, `lake`), Isabelle, Dafny, Z3, and
CVC5. No formal-proof project/configuration was found among the inspected
repository artifacts. No proof was run, no proof certificate was generated,
and no solver result is claimed.

Recommended machine-checkable progression, without presuming a tool:

1. Formalize GF(2) polynomial bit encodings, polynomial remainder, Rabin's
   irreducibility criterion, and the `a`-order calculation. Prove the
   production shift/XOR multiplication and inverse functions refine those
   definitions.
2. Formalize `B`, its transpose syndrome map, the dual Reed–Solomon
   construction and minimum distance 71. Prove THEOREM-028-02 and
   THEOREM-028-06/07 against that representation.
3. Prove the key-equation EEA theorem, including bounded-state capacities,
   strict remainder-degree decrease, round limit, threshold, and the
   final-`t1` normalization. This is the main missing classical
   implementation proof.
4. Prove P022's bounded convolution equals the polynomial remainder,
   P023's scan equals the mathematical root set, and P024's derivative
   ratio refines THEOREM-028-04. Explicitly model rejected roots,
   zero denominator, and zero-syndrome terminal behavior.
5. Prove the P025 public result invariant and the no-partial-payload
   failure contract; specify separately which exceptions are expected
   mathematical rejections versus implementation faults.
6. Only after the classical refinement proof, specify a total reversible
   basis-state map, prove injectivity/full-domain extension and workspace
   cleanup, and validate the paper's phase relation and wire mapping.

The above is a proposed proof-obligation order, not a claim that the
repository is already formalized or that any particular assistant is
approved to build a quantum circuit.

## 8. P025 assurance reassessment and remaining limitations

**P025 overall assurance remains PARTIAL.** Mathematical uniqueness and the
syndrome/locator/evaluator/magnitude identities are derivable under the
stated DQI contracts. Independent tests provide meaningful evidence on an
exhaustive reduced model and selected production vectors. The exact bounded
EEA implementation has not been formally proved to return the required
locator for every promised syndrome, and P026/P027 did not exhaust the
production domain.

Outstanding classical obligations:

1. Prove P018's bounded EEA transition schedule and final `t1` locator
   correspondence for every nonzero syndrome generated by at most 35
   errors.
2. Prove the production field and polynomial helper implementations refine
   the mathematical operations for all valid values, or exhaust their finite
   tables where feasible.
3. Resolve the P027-recorded exception-boundary limitation: generic
   `TypeError`/`ValueError` raised inside a stage can be classified as an
   expected stage failure even if caused by an internal bug. No change was
   authorized or made here.
4. Independently establish the code construction/minimum-distance premise
   if proof obligations must be closed without relying on the primary paper.

Outstanding reversible/circuit blockers include wire serialization, a
complete total operation off the promised domain, reversible EEA state
history, temporary-value lifecycle, zero-inversion handling, phase
correction, all-workspace-zero proof, and verifier/resource conformance.
Classical success is not a reversible full-decoder proof.

## 9. Files and validation

### Files

- Created: `docs/research/DQI_P028_FORMAL_MATHEMATICAL_CORRECTNESS_SPECIFICATION.md`
- Modified: none.
- Deleted: none.
- Production source and historical reports: unchanged.

### Validation

P028 is documentation-only; no DQI tests, syntax checks, formal tools, or
INVSQRT code were run for this phase. The mathematical residue/gcd
calculations recorded in §3.1 were independently executed with a small
standalone GF(2)[X] arithmetic script; they do not constitute a formal
certificate.

The new report was checked for trailing whitespace and `git diff --check`
was run. The report is untracked in this worktree, so `git diff --check`
alone does not include it; its contents were separately checked. Final
branch and HEAD remained `feat/dqi-decoder` and
`a93ba81850d9a017297f65d254527732b0112fa3`. All pre-existing staged,
tracked, and untracked work listed in §2.1 was preserved.

P028 stops here. It does not begin P029.
