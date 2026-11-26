# DQI-P034-A — EEA Mathematical Invariant and Source Correspondence Audit

## 1. Executive summary

P034-A audited the actual worktree implementation of the bounded iterative
EEA in `src/dqi_decoder/iterative_eea.py` against the P029 promised
nonzero-syndrome domain. The implementation uses the standard initialized
EEA state, performs exact polynomial division, updates the two Bézout
coefficient pairs with the characteristic-two recurrence, transfers the
results into fixed-width next-state registers, and checks the Bézout
identities after every active transition.

The abstract invariant is:

```text
A = z^70
B = S(z), nonzero

r0 = s0*A + t0*B
r1 = s1*A + t1*B
```

with state mapping `(r0,r1,s0,s1,t0,t1) =
(R[k-1],R[k],U[k-1],U[k],V[k-1],V[k])`. For quotient `q` and remainder
`r2` satisfying `r0 = q*r1 + r2`, the implementation computes
`s2 = s0 + q*s1`, `t2 = t0 + q*t1` and shifts to
`(r1,r2,s1,s2,t1,t2)`. Addition equals subtraction over GF(2^12), whose
field addition is XOR.

The abstract recurrence preserves the two Bézout identities by direct
substitution. P029 separately proves the degree and termination claims
needed for the P008-shaped domain. Direct source inspection found a
matching implementation path: `_compose_one_round` invokes the P016
capacity-aware transition, checks source preservation and output widths,
verifies high coefficient windows before copying, pads the remainder into
its next state register, and replays the transition to clear full-width
outputs. `_run_bounded_schedule` independently checks Bézout identities on
the initial state and after each active step.

An independent trace audit compared **10 supported-domain traces** (two
seeds each at error weights 1, 2, 17, 34, and 35), comprising **179 active
rounds**, against the P033 test-local polynomial EEA oracle. It additionally
checked each state identity, division relation, both coefficient updates,
next-state transfer, register width, high-window degree bound, and
termination. A separate `S(z)=z^35` case was checked only as an
off-promise counterexample. No defect was reproduced.

**Classification:** the abstract recurrence and its inductive invariant
are **PROVEN** by the hand derivation below, conditional on correct field
arithmetic and exact polynomial division. The observed Python-to-recurrence
correspondence is **TEST-SUPPORTED** for the listed finite vectors and
**PARTIAL** as a universal source-refinement claim: no proof assistant or
machine-checked source semantics was used. This audit does not prove the
complete decoder or quantum-circuit reversibility.

## 2. P032/P033 handoff reconciliation

The actual P032 report,
`docs/research/DQI_P032_DECODER_CONTRACT_INTEGRATION_AUDIT.md`, recommends
a source-level refinement argument or independently checkable proof for
the P018-to-P025 pipeline, with the P008 promised set explicit. It retains
the distinction between supported-domain syndromes and arbitrary
fixed-width tuples.

The actual P033 report,
`docs/research/DQI_P033_PRODUCTION_FIELD_DIFFERENTIAL_VALIDATION_REPORT.md`,
records deterministic production-field differential tests, five EEA
inputs, and an unresolved source-refinement gap. Its recommendation is to
retain the proof-oriented direction.

P034-A narrows that proof-oriented priority to the EEA recurrence,
invariant, capacity transfer, and termination boundary. It uses direct
source evidence plus an expanded finite trace check; it does not claim to
machine-check the Python source or prove P018–P025 as a whole. P034-B
should therefore continue with a separately scoped, independently
checkable source-refinement argument, not broader sampled tests alone.

## 3. Repository state and preservation

| Item | At start | At completion |
|---|---|---|
| Repository path | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` | Same |
| Branch | `feat/dqi-decoder` | `feat/dqi-decoder` |
| HEAD | `a93ba81850d9a017297f65d254527732b0112fa3` | Same |
| Staged changes | None | None |
| Tracked modifications | `src/dqi_decoder/iterative_eea.py`, `tests/dqi_decoder/test_iterative_eea.py` | Preserved; not modified by P034-A |
| Pre-existing untracked paths | P020–P033 reports, decoder modules/tests, caches, `src/invsqrt_opt/`, and other DQI artifacts listed below | Preserved; only this P034-A report added |

The initial untracked paths were:

- Reports: `docs/research/DQI_P020_ZERO_SYNDROME_HANDLING_REPORT.md`,
  `DQI_P021_ERROR_LOCATOR_POLYNOMIAL_REPORT.md`,
  `DQI_P022_ERROR_EVALUATOR_POLYNOMIAL_REPORT.md`,
  `DQI_P023_ERROR_LOCATION_ROOT_EVALUATION_REPORT.md`,
  `DQI_P024_ERROR_MAGNITUDE_COMPUTATION_REPORT.md`,
  `DQI_P025_FULL_DECODER_INTEGRATION_REPORT.md`,
  `DQI_P026_INDEPENDENT_END_TO_END_AUDIT_REPORT.md`,
  `DQI_P027_ASSURANCE_GAP_CLOSURE_REPORT.md`,
  `DQI_P028_FORMAL_MATHEMATICAL_CORRECTNESS_SPECIFICATION.md`,
  `DQI_P029_BOUNDED_EEA_LOCATOR_CORRECTNESS_AUDIT.md`,
  `DQI_P030_EEA_IMPLEMENTATION_CORRESPONDENCE_AUDIT.md`,
  `DQI_P031_FAILURE_TAXONOMY_AND_EXCEPTION_BOUNDARY_AUDIT.md`,
  `DQI_P032_DECODER_CONTRACT_INTEGRATION_AUDIT.md`, and
  `DQI_P033_PRODUCTION_FIELD_DIFFERENTIAL_VALIDATION_REPORT.md`.
- Production modules: `src/dqi_decoder/error_evaluator.py`,
  `error_locations.py`, `error_magnitudes.py`, `full_decoder.py`, and
  `locator_polynomial.py`.
- Tests: `tests/dqi_decoder/test_error_evaluator.py`,
  `test_error_locations.py`, `test_error_magnitudes.py`,
  `test_full_decoder.py`, `test_locator_polynomial.py`,
  `test_p026_independent_audit.py`,
  `test_p027_assurance_gap_closure.py`, and
  `test_p033_production_field_validation.py`.
- Existing untracked directories: `src/dqi_decoder/__pycache__/`,
  `src/invsqrt_opt/`, `tests/__pycache__/`, and
  `tests/dqi_decoder/__pycache__/`.

The existing tracked modifications and every listed untracked path were
preserved. The only created file is this report. No files were modified or
deleted. No branch or Git-history operation was performed; nothing was
staged or committed. No P034-B or P035 work was started.

## 4. Actual files, symbols, and evidence inspected

### Production source

- `src/dqi_decoder/iterative_eea.py`
  - `EEAState` (lines 32–39), `EEAAroundTrace` (45–61),
    `BoundedEEAResult` (63–72), and `ZeroSyndromeTerminal` (75–81).
  - `_degree` (84–89), `_fresh_copy` (91–101),
    `_copy_proven_window` (103–114), and
    `_validate_initial_syndrome` (116–131).
  - `_verify_bezout_state` (133–164),
    `_compose_one_round` (166–272),
    `_run_bounded_schedule` (274–356), and public
    `xor_accumulate_bounded_iterative_eea` (358–398).
- `src/dqi_decoder/polynomial.py`
  - `normalize` (10–16), `degree` (18–20),
    `add_polynomials` (23–36), `multiply_polynomials` (48–64), and
    `divide_polynomials` (67–91).
- `src/dqi_decoder/field.py`
  - Field parameters (3–8), `validate_element` (11–22), `add` (25–30),
    `multiply` (32–48), and `inverse` (70–75).
- `src/dqi_decoder/reversible_eea.py`
  - Capacity constants (19–30), `_output_widths` (101–109),
    `_compute_accumulate_uncompute` (112 onward), and
    `xor_accumulate_capacity_aware_eea_transition` (307 onward).
- `src/dqi_decoder/reversible_division.py`
  - Division input maxima (13–15), scratch division computation
    (`_compute_accumulate_uncompute`, 93 onward), and public
    `xor_accumulate_polynomial_division` (281 onward).
- `src/dqi_decoder/locator_polynomial.py`
  - `_validate_eea_result` (47–139) and
    `xor_accumulate_error_locator` (141 onward), inspected for the
    downstream use of final `t1`.

### Historical specifications and reports

Located by repository search and read at their actual paths:

- `docs/research/DQI_P014_EEA_STATE_CAPACITY_AND_ITERATION_CONTRACT.md`
- `docs/research/DQI_P015_CAPACITY_GENERALIZED_REVERSIBLE_DIVISION_REPORT.md`
- `docs/research/DQI_P016_CAPACITY_GENERALIZED_REVERSIBLE_EEA_SINGLE_STEP_REPORT.md`
- `docs/research/DQI_P017_ITERATIVE_EEA_STATE_CLOSURE_AND_COMPOSITION_FEASIBILITY.md`
- `docs/research/DQI_P018_BOUNDED_ITERATIVE_REVERSIBLE_EEA_CONTROLLER_REPORT.md`
- `docs/research/DQI_P029_BOUNDED_EEA_LOCATOR_CORRECTNESS_AUDIT.md`
- `docs/research/DQI_P030_EEA_IMPLEMENTATION_CORRESPONDENCE_AUDIT.md`
- `docs/research/DQI_P032_DECODER_CONTRACT_INTEGRATION_AUDIT.md`
- `docs/research/DQI_P033_PRODUCTION_FIELD_DIFFERENTIAL_VALIDATION_REPORT.md`

All required reports were available. No missing evidence path was
encountered.

### Tests

- `tests/dqi_decoder/test_iterative_eea.py`, including
  `_reference_iterative` and
  `test_exhaustive_small_field_multiround_domains`.
- `tests/dqi_decoder/test_reversible_eea.py`, including independent
  division, coefficient recurrence, and P016 transition tests.
- `tests/dqi_decoder/test_locator_polynomial.py`,
  `test_independent_locator_vectors_match_eea_mapping`.
- `tests/dqi_decoder/test_p033_production_field_validation.py`,
  especially `_reference_eea` (lines 259–279),
  `_pattern` (232–258), and
  `test_eea_final_state_and_active_trace_match_independent_polynomial_euclid`
  (starting at line 412).

The tracked EEA source/test changes existed before P034-A. Their live
contents were audited as-is. The production source was not edited.

## 5. Mathematical recurrence and representation

### 5.1 Field and polynomial conventions

The field is polynomial-basis GF(2^12), with integer elements `0..4095`,
modulus `0x1053` (`field.py`, lines 3–8). Coefficient-wise field addition
is XOR (`field.py`, lines 25–30); multiplication reduces modulo that
polynomial (`field.py`, lines 32–48). `validate_element` rejects non-`int`
values and values outside the field range (`field.py`, lines 11–22).

Polynomial tuples are low-degree first: index 0 is the constant
coefficient. The canonical `polynomial.py` API trims high trailing zeros
and represents zero as `()` (`normalize`, lines 10–16; `degree`, lines
18–20). The fixed-width register APIs instead require nonempty tuples,
retain their widths, and represent zero by an all-zero tuple.
`iterative_eea._degree` (lines 84–89) computes the effective degree from
the high end of those fixed-width tuples.

P018's production EEA uses the P016 reversible-register transition and
P015 reversible division, not `polynomial.divide_polynomials` directly.
The canonical arithmetic module provides the same field/polynomial
conventions; the independent P033 oracle uses its own carryless
multiplication and polynomial long division.

### 5.2 Initial mathematical state

Let `A(z)=z^70` and `B(z)=S(z)`. On the nonzero P008 promised domain,
`deg(B)<=69`. Set:

```text
R[-1] = A       R[0] = B
U[-1] = 1       U[0] = 0
V[-1] = 0       V[0] = 1
R[i] = U[i] A + V[i] B.
```

The actual fixed-width tuple initialization in
`xor_accumulate_bounded_iterative_eea` is:

```text
r0 = z^70, 71 slots
r1 = B padded with zeros to 70 slots
s0 = 1 padded to 35 slots; s1 = 0 padded to 35 slots
t0 = 0 padded to 36 slots; t1 = 1 padded to 36 slots
```

The source constructs these registers at lines 377–389 after validating
and padding the input at lines 116–131 and branching zero syndrome to
`ZeroSyndromeTerminal` at lines 367–375. Thus the initial identities are:

```text
r0 = 1*A + 0*B = A
r1 = 0*A + 1*B = B.
```

### 5.3 Division and coefficient update

At an active round, `r1` is nonzero and `deg(r1)>=35`. P016 computes
`q` and `r2` with the exact polynomial division relation:

```text
r0 = q*r1 + r2
r2 = 0 or deg(r2) < deg(r1).
```

The P016 compute path checks this reconstruction (`reversible_eea.py`,
`_compute_accumulate_uncompute`, lines 112 onward). Polynomial long
division is over the repository field; addition/subtraction coincide
because the field has characteristic two.

P016 computes the next Bézout coefficients:

```text
s2 = s0 + q*s1
t2 = t0 + q*t1.
```

The next state produced in `_compose_one_round` is the fixed-width version
of:

```text
(r0', r1', s0', s1', t0', t1')
  = (r1, r2, s1, s2, t1, t2).
```

In the task notation, for iteration index `i`:

```text
r_i     = s_i A + t_i B
r_{i+1} = r_{i-1} + q_i r_i
s_{i+1} = s_{i-1} + q_i s_i
t_{i+1} = t_{i-1} + q_i t_i.
```

These are exactly the operations in the current P016/P018 path, subject to
the fixed state naming/index mapping below.

## 6. Inductive invariant derivation

### Base case

At initialization:

```text
r0 = s0*A + t0*B = 1*A + 0*B = A
r1 = s1*A + t1*B = 0*A + 1*B = B.
```

Therefore both state Bézout identities hold.

### Inductive step

Assume before an active iteration:

```text
r0 = s0*A + t0*B
r1 = s1*A + t1*B.
```

By division and the update:

```text
r2 = r0 + q*r1
   = (s0*A + t0*B) + q*(s1*A + t1*B)
   = (s0 + q*s1)*A + (t0 + q*t1)*B
   = s2*A + t2*B.
```

The `+` signs are correct because in characteristic two subtraction is
addition. The shifted next state has:

```text
r0' = r1 = s1*A + t1*B = s0'*A + t0'*B
r1' = r2 = s2*A + t2*B = s1'*A + t1'*B.
```

This proves the abstract recurrence preserves both identities by
induction, assuming the division identity and exact coefficient
calculations.

### Runtime checks in the source

`_verify_bezout_state` (`iterative_eea.py`, lines 133–164) computes
`s*A + t*B` for each of the two state remainders using polynomial
multiply/add and compares against the corresponding fixed-width remainder.
`_run_bounded_schedule` (lines 274–356) invokes it for the initial state
and after every active transition when `verify_bezout=True`; the public
entry point passes `verify_bezout=True` (lines 390–398).

These runtime checks use production polynomial-register operations. They
are implementation assertions, not an independent proof. The independent
validation below separately computes expected updates and identities.

## 7. Mathematical-to-source correspondence

The names in the `EEAState` object are a sliding window, not the fixed
initial polynomial names `A` and `B`.

| Mathematical object | Actual source variable / expression | Source function and lines | Evidence |
|---|---|---|---|
| Fixed dividend `A=z^70` | `dividend` | `xor_accumulate_bounded_iterative_eea`, lines 377–379 | Constructed as 70 zeros followed by 1 |
| Fixed input polynomial `B=S` | `original_syndrome`; padded state copy `initial_syndrome` | `_validate_initial_syndrome`, lines 116–131; public function, lines 367–389 | Input retained, then zero-padded to the 70-slot state register |
| `R[k-1]` | `state.r0` / `current.r0` | `_compose_one_round`, lines 166–272; `_run_bounded_schedule`, lines 274–356 | Prior remainder in the sliding state |
| `R[k]` | `state.r1` / `current.r1` | Same | Current divisor; its effective degree controls activity |
| `U[k-1]` | `state.s0` / `current.s0` | Same | Prior coefficient of fixed dividend `A` |
| `U[k]` | `state.s1` / `current.s1` | Same | Current coefficient of `A` |
| `V[k-1]` | `state.t0` / `current.t0` | Same | Prior coefficient of fixed syndrome `B` |
| `V[k]` | `state.t1` / `current.t1` | Same | Current coefficient of `B` |
| Quotient `q_i` | `quotient` (P016 output); recorded as `EEAAroundTrace.quotient` | `reversible_eea.py`, capacity-aware transition at line 307 onward; `iterative_eea.py`, lines 166–272 | Compared against the exact division quotient |
| Next remainder `r2` / `R[k+1]` | `remainder` (P016 output); `EEAAroundTrace.remainder` | Same | Padded and transferred into `next_state.r1` |
| `U[k+1]` | `s2_wide`, then low-window `s2` in trace and `next_state.s1` | `_compose_one_round`, lines 166–272 | `s0 + q*s1`, full target then checked window transfer |
| `V[k+1]` | `t2_wide`, then low-window `t2` in trace and `next_state.t1` | `_compose_one_round`, lines 166–272 | `t0 + q*t1`, full target then checked window transfer |
| Sliding-state transfer | `next_state = EEAState(...)` | `_compose_one_round`, lines 215–239 | `(r1,r2,s1,s2,t1,t2)` with explicit zero-padding |
| Active-step decision | `current_degree = _degree(current.r1)` | `_run_bounded_schedule`, lines 300–356 | Active iff nonzero and degree is at least threshold |
| Final threshold state | `current`, returned as `BoundedEEAResult.final_state` | `_run_bounded_schedule`, lines 343–356 | Must have degree below 35, or raises `EEAInvariantError` |

The first six state fields are explicitly declared in `EEAState`
(`iterative_eea.py`, lines 32–39). `EEAAroundTrace` retains the source and
next state and the four active transition outputs (lines 45–61).

## 8. Capacity and bounded-window analysis

### Allocated tuple widths

The source capacity constants are provided by P015/P016:

| Register | Allocated width | Source basis |
|---|---:|---|
| `r0` | 71 | `MAX_EEA_R0_WIDTH`; `reversible_eea.py`, lines 19–20 |
| `r1` | 70 | `MAX_EEA_R1_WIDTH`; same |
| `s0`, `s1` | 35 each | `MAX_EEA_S_COEFFICIENT_WIDTH`; line 21 |
| `t0`, `t1` | 36 each | `MAX_EEA_T_COEFFICIENT_WIDTH`; line 22 |
| `q` target | `len(r0)=71` | `_output_widths`, `reversible_eea.py`, lines 101–109; P015 rule |
| `r2` target | `max(1,len(r1)-1)=69` | Same; current `r1` has 70 declared slots |
| `s2` full target | `max(len(s0),len(r0)+len(s1)-1)=105` | `_output_widths`; maximum constant at lines 25–26 |
| `t2` full target | `max(len(t0),len(r0)+len(t1)-1)=106` | `_output_widths`; maximum constant at lines 28–30 |

These are tuple allocations. They must not be confused with the
significant polynomial degree.

### Mathematical support bounds

For the P008-shaped initialization, let `m=deg(A)=70`,
`n=deg(B)<=69`; at an active state let
`p=deg(r0)` and `d=deg(r1)`, so `35<=d<p<=70`.
Polynomial division gives `deg(q)=p-d<=35`, hence at most 36 nonzero
quotient coefficients. The 71-slot quotient target is wider because P015
uses the general declared dividend width.

The standard EEA coefficient degree bounds recorded in P014 and proved in
P029 imply, for an active update:

```text
deg(s2) <= n-d <= 69-35 = 34  => at most 35 coefficients
deg(t2) <= m-d <= 70-35 = 35  => at most 36 coefficients.
```

These support bounds depend on the standard initialization and valid
remainder/coefficient history; they are not bounds for arbitrary six-tuples
accepted by the lower-level P016 transition.

### Full intermediates, transfer, and no truncation

P016 uses full declared-width products:

- `q*r1`: `71+70-1=140` slots for its identity reconstruction.
- `q*s1`: `71+35-1=105` slots.
- `q*t1`: `71+36-1=106` slots.

`_compose_one_round` allocates the full 105/106 `s2`/`t2` targets,
requires exact output widths, and checks the tails above slots 34/35 are
all zero before `_copy_proven_window` copies the low 35/36 slots
(`iterative_eea.py`, lines 166–239). The P029 mathematical bounds explain
why these tails are zero on invariant-valid states. If a tail is nonzero,
the controller raises `EEAInvariantError`; it does not silently discard
that coefficient.

The 69-slot remainder target is sufficient because division gives
`deg(r2)<deg(r1)<=69` on active rounds. The next `r1` is padded back to
70 slots; the next `r0` is padded to 71. `s` and `t` state windows retain
their fixed widths. The old source bank remains immutable while the new
`EEAState` is constructed. P016 is then called again with the complete
computed outputs as XOR targets so the modeled full-width outputs clear;
cleanup and source preservation are checked before the transition is
recorded.

This is bounded classical tuple/register-model behavior. It is not a
gate-level reversible circuit proof.

## 9. Termination and promised-domain boundary

The public schedule constants are `EEA_THRESHOLD=35` and
`EEA_MAX_ROUNDS=35` (`iterative_eea.py`, lines 21–22). The input shape is
validated as a nonempty tuple with at most 70 field elements; the
all-zero polynomial returns a distinct `ZeroSyndromeTerminal` before
division (`_validate_initial_syndrome`, lines 116–131; public entry point,
lines 358–398).

`_run_bounded_schedule` examines the effective degree of `current.r1`
before every schedule slot. A zero or below-threshold remainder produces
an inactive no-op trace entry; active steps call `_compose_one_round`.
After 35 slots, a still-active degree causes `EEAInvariantError`; otherwise
the termination reason is `zero_remainder` or `below_threshold`
(`iterative_eea.py`, lines 300–356).

For every accepted nonzero P018-shaped polynomial, strict degree decrease
and initial degree at most 69 imply no more than 35 active divisions.
Within the P029 promised nonzero domain, P029's Vandermonde argument
excludes zero remainder while the active divisor has degree at least 35:
if the first 35 syndrome coefficients were all zero, the first `t`
equations for `t<=35` errors would form a nonsingular Vandermonde system,
forcing all nonzero error magnitudes to zero, a contradiction. Therefore
the promised nonzero path reaches a **nonzero** remainder of degree below
35; the zero error pattern is handled separately by P020.

The arbitrary tuple `S(z)=z^35` is not in the theorem's stated
error-generated domain. It divides `z^70` exactly, yielding zero
remainder after one active round and `t1=z^35`; P021 subsequently rejects
the zero locator constant. P029 and the P033 report both identify this as
an off-promise example, not a counterexample to the promised-domain
theorem. P034-A makes no arbitrary-input termination or locator-validity
claim beyond the bounded shape contract.

## 10. Independent trace methodology and results

### Existing independent oracle

The P033 oracle is not a wrapper around production arithmetic:

- `_ref_multiply` uses carryless integer multiplication and reduction
  modulo the explicit `0x1053` polynomial.
- `_ref_divide_polynomials` performs independent long division using
  `_ref_inverse` and `_ref_multiply`.
- `_reference_eea` (P033 test lines 259–279) initializes
  `(z^70,S,1,0,0,1)`, runs independent quotient/remainder calculation,
  applies `s2=s0+q*s1` and `t2=t0+q*t1`, and shifts its mathematical
  state.
- The existing P033 unit test compares every active production
  `q,r,s2,t2` and all six final state registers for weights 1, 17, 35,
  plus `S=z^35` and a deterministic dense tuple.

The P033 test did not include EEA traces at weights 2 or 34, nor did it
explicitly calculate both Bézout identities at every production trace
state. P034-A added no test file; the following inline independent audit
expanded those checks.

### P034-A expanded trace audit

For both fixed pattern seeds `0xD033` and `0xD134`, the P033 test-local
`_pattern` and `_ref_syndrome` generated cases of weights 1, 2, 17, 34,
and 35. For each case, the audit:

1. Compared the 35-slot trace schedule and active-round count with the
   independent Euclidean oracle.
2. Checked exact initial state widths and padding.
3. Independently reconstructed both Bézout identities at the initial
   state and after every active transition.
4. Compared each quotient, remainder, `s2`, and `t2` to the oracle.
5. Rechecked `r0=q*r1+r2`, both coefficient update equations, and strict
   remainder-degree decrease independently.
6. Checked next-state transfer, fixed register widths, coefficient
   support bounds, trace metadata, inactive no-op behavior, final state,
   and termination reason.

The off-promise `S=z^35` input was run separately with the same oracle and
checks; it was excluded from every promised-domain count.

| Cases | Active rounds | Check batches | Result |
|---|---:|---:|---|
| Weight 1, seeds `0xD033` and `0xD134` | 2 | 82 | Pass |
| Weight 2, seeds `0xD033` and `0xD134` | 4 | 92 | Pass |
| Weight 17, seeds `0xD033` and `0xD134` | 34 | 242 | Pass |
| Weight 34, seeds `0xD033` and `0xD134` | 68 | 412 | Pass |
| Weight 35, seeds `0xD033` and `0xD134` | 70 | 422 | Pass |
| **Promised-domain total: 10 traces** | **178** | **1,250** | **Pass** |
| Off-promise `S=z^35` | 1 | 41 | Pass; excluded from theorem |
| **All 11 traces** | **179** | **1,291** | **Pass** |

“Check batches” counts the explicit groups maintained by the inline
verification runner, not a unittest assertion counter. It includes a
grouped check for each inactive trace slot. The cases were deterministic;
no random generator was used in this audit beyond the P033 helper, whose
positions and magnitudes are reproducible from the two fixed seeds.

The prior P018 tests also enumerate all 65,191 ordered pairs of nonzero
two-coefficient polynomials over GF(2^2), GF(2^3), and GF(2^4) for the
specified reduced-field, threshold-1 test domain. That evidence is
exhaustive only for that reduced input domain. It does not prove the
GF(2^12) implementation universally. P034-A's 10 production-field traces
remain finite sampled evidence.

### Exact test commands and results

Focused EEA and locator regressions used the `unittest` counting runner
over these three files:

```text
tests/dqi_decoder/test_iterative_eea.py
tests/dqi_decoder/test_reversible_eea.py
tests/dqi_decoder/test_locator_polynomial.py
```

Exact command:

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

suite = unittest.TestSuite()
loader = unittest.defaultTestLoader
for pattern in (
    'test_iterative_eea.py',
    'test_reversible_eea.py',
    'test_locator_polynomial.py',
):
    suite.addTests(loader.discover('tests/dqi_decoder', pattern=pattern))
start = time.perf_counter()
result = unittest.TextTestRunner(
    verbosity=1,
    resultclass=CountingResult,
).run(suite)
print(
    f'P034-A focused EEA/locator tests: tests={result.testsRun}, '
    f'subtests={result.subtests_run}, failures={len(result.failures)}, '
    f'errors={len(result.errors)}, skipped={len(result.skipped)}, '
    f'runtime={time.perf_counter()-start:.3f}s'
)
sys.exit(not result.wasSuccessful())
PY
```

Result: **33 tests, 100 subtest callbacks, 0 failures, 0 errors,
0 skipped; 39.778 seconds**.

The complete DQI suite command was:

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
print(f'P034-A complete DQI suite: tests={result.testsRun}, subtests={result.subtests_run}, failures={len(result.failures)}, errors={len(result.errors)}, skipped={len(result.skipped)}, runtime={time.perf_counter()-start:.3f}s')
sys.exit(not result.wasSuccessful())
PY
```

Result: **193 tests, 7,728 subtest callbacks, 0 failures, 0 errors,
0 skipped; 172.375 seconds**.

The 11-case inline independent trace audit used the P033 test module
without changing it:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:tests/dqi_decoder python - <<'PY'
from test_p033_production_field_validation import (
    _PATTERN_SEEDS, _pattern, _ref_add_polynomials,
    _ref_multiply_polynomials, _reference_eea, _ref_syndrome, _trim,
)
from dqi_decoder.iterative_eea import xor_accumulate_bounded_iterative_eea
from dqi_decoder.reversible_eea import (
    MAX_EEA_R0_WIDTH, MAX_EEA_R1_WIDTH,
    MAX_EEA_S_COEFFICIENT_WIDTH, MAX_EEA_T_COEFFICIENT_WIDTH,
)

A = (0,) * 70 + (1,)
def deg(poly):
    return len(_trim(poly)) - 1
def padded(poly, width):
    p = _trim(poly)
    assert len(p) <= width
    return p + (0,) * (width - len(p))
def state_values(state):
    return tuple(_trim(reg) for reg in state.as_registers())
def bezout(state, dividend, syndrome):
    for r, s, t in ((state.r0, state.s0, state.t0),
                    (state.r1, state.s1, state.t1)):
        lhs = _ref_add_polynomials(
            _ref_multiply_polynomials(_trim(s), _trim(dividend)),
            _ref_multiply_polynomials(_trim(t), _trim(syndrome)),
        )
        assert lhs == _trim(r), (lhs, _trim(r))
def check_case(label, syndrome):
    expected_steps, expected_final = _reference_eea(syndrome)
    actual = xor_accumulate_bounded_iterative_eea(syndrome)
    assert len(actual.trace) == 35
    assert actual.active_rounds == len(expected_steps)
    assert actual.initial_state.r0 == A
    assert actual.initial_state.r1 == padded(syndrome, MAX_EEA_R1_WIDTH)
    assert actual.initial_state.s0 == (1,) + (0,) * 34
    assert not any(actual.initial_state.s1)
    assert not any(actual.initial_state.t0)
    assert actual.initial_state.t1 == (1,) + (0,) * 35
    current = actual.initial_state
    bezout(current, A, syndrome)
    active, checks = 0, 1
    for trace in actual.trace:
        assert trace.source_state == current
        if not trace.active:
            assert trace.next_state == current
            assert all(value is None for value in (
                trace.quotient, trace.remainder, trace.s2, trace.t2
            ))
            assert (trace.source_preserved and trace.high_windows_zero
                    and trace.temporary_outputs_cleared)
            checks += 1
            continue
        q_exp, r_exp, s_exp, t_exp = expected_steps[active]
        q, r, s2, t2 = (
            trace.quotient, trace.remainder, trace.s2, trace.t2
        )
        assert (len(q), len(r), len(s2), len(t2)) == (
            MAX_EEA_R0_WIDTH, MAX_EEA_R1_WIDTH - 1,
            MAX_EEA_S_COEFFICIENT_WIDTH, MAX_EEA_T_COEFFICIENT_WIDTH
        )
        assert (_trim(q), _trim(r), _trim(s2), _trim(t2)) == (
            q_exp, r_exp, s_exp, t_exp
        )
        assert _ref_add_polynomials(
            _ref_multiply_polynomials(_trim(q), _trim(current.r1)),
            _trim(r),
        ) == _trim(current.r0)
        assert _ref_add_polynomials(
            _trim(current.s0),
            _ref_multiply_polynomials(_trim(q), _trim(current.s1)),
        ) == _trim(s2)
        assert _ref_add_polynomials(
            _trim(current.t0),
            _ref_multiply_polynomials(_trim(q), _trim(current.t1)),
        ) == _trim(t2)
        assert not r_exp or deg(r_exp) < deg(current.r1)
        assert deg(current.r1) >= 35
        assert not s_exp or deg(s_exp) <= 34
        assert not t_exp or deg(t_exp) <= 35
        expected_next = (
            padded(current.r1, 71), padded(r, 70),
            padded(current.s1, 35), padded(s2, 35),
            padded(current.t1, 36), padded(t2, 36),
        )
        assert state_values(trace.next_state) == tuple(
            _trim(register) for register in expected_next
        )
        assert (trace.source_preserved and trace.high_windows_zero
                and trace.temporary_outputs_cleared
                and trace.source_destination_registers_distinct)
        current = trace.next_state
        bezout(current, A, syndrome)
        active += 1
        checks += 6
    assert active == len(expected_steps)
    assert state_values(current) == expected_final
    assert deg(current.r1) < 35
    assert actual.termination_reason == (
        "zero_remainder" if deg(current.r1) < 0 else "below_threshold"
    )
    print(f"{label}: active_rounds={active}, schedule_slots=35, "
          f"independent_checks={checks}, "
          f"terminal={actual.termination_reason}, "
          f"final_r1_degree={deg(current.r1)}")
    return active, checks

for weight in (1, 2, 17, 34, 35):
    for seed in _PATTERN_SEEDS:
        check_case(
            f"weight={weight},seed=0x{seed:04X}",
            _ref_syndrome(_pattern(weight, seed)),
        )
check_case("off-promise S=z^35", (0,) * 35 + (1,) + (0,) * 34)
PY
```

The inline command's exact deterministic inputs and per-case outcomes are
tabulated above. It completed with 179 active rounds and 1,291 check
batches, all passing. It was an ephemeral command, not a committed or
persisted test artifact.

## 11. Proof boundary and unverified assumptions

| Claim | Classification | Boundary |
|---|---|---|
| Abstract EEA recurrence preserves both Bézout identities | **PROVEN** | Hand derivation by induction, assuming exact division and field/polynomial operations |
| P029 remainder-degree and 35-round bound | **PROVEN** | P029 hand proof, on its stated standard initialization and domain; not machine checked |
| P029 promised-domain locator theorem | **PROVEN** | Mathematical theorem for nonzero syndromes generated by weight-at-most-35 patterns, conditional on stated code/field conventions |
| Exact worktree source matches recurrence at tested transitions | **TEST-SUPPORTED** | P033 oracle plus 11-trace independent verification; finite cases |
| Runtime Bézout checks run for every active worktree transition | **TEST-SUPPORTED** | Source calls `_verify_bezout_state`; tested behavior, not formal Python semantics |
| Universal Python source refinement for all promised GF(2^12) syndromes | **PARTIAL** | No machine-checked proof or exhaustive production-domain testing |
| Arbitrary tuple membership or decoding behavior | **PARTIAL** | Not covered by P029 theorem; no general membership classifier |
| Gate-level quantum reversibility | **BLOCKED** | No quantum circuit or gate-level proof in this scope |
| Complete decoder correctness | **PARTIAL** | P034-A audits EEA only; downstream stages are outside this proof claim |

Unverified assumptions are: the P008 field/code parameters and minimum
distance contract are correct; the modulus and basis have the documented
interpretation; P015 division and P009/P010 arithmetic satisfy their
contracts universally; the Python execution of the inspected code follows
ordinary semantics; and P029's hand derivations have no algebraic error.
P034-A does not create proof-assistant certificates or claim
machine-checked formalization.

## 12. Defects and source changes

No concrete recurrence, invariant, capacity-transfer, or termination
defect was reproduced. The current tracked modification to
`iterative_eea.py` and its matching test modification predate this audit;
they were inspected and preserved. P034-A made no production or test
changes.

The source's internal `_verify_bezout_state` uses production
polynomial-register primitives, which is an evidence limitation rather
than a reproduced defect. The independent oracle and trace checks provide
separate finite comparisons but do not eliminate that universal proof gap.

## 13. Recommended P034-B scope

P034-B should continue P032/P033's proof-oriented recommendation, limited
to an independently checkable source-refinement argument for the bounded
EEA transition and loop. It should define the semantic relation between
fixed-width tuple registers and canonical polynomials; prove P015 division
outputs satisfy the polynomial identity and remainder bound; prove P016
updates preserve Bézout rows; prove P018's bounded-window transfers preserve
all coefficients; and prove the schedule's terminal result refines the
abstract thresholded EEA on the P029 promised nonzero domain. It should
separately retain the P020 zero terminal and exclude arbitrary
fixed-width tuples from the promised-domain theorem unless independently
proved.

If machine-checking is attempted, specify the logic, tool/version,
definitions, assumptions, and proof artifact; do not describe a
hand-written derivation or finite test as a machine-checked certificate.
Do not extend this phase into P035, a full-decoder proof, a quantum
circuit, or gate-level reversibility.

## 14. Final validation, preservation, and stop

- Initial and final branch: `feat/dqi-decoder`.
- Initial and final HEAD:
  `a93ba81850d9a017297f65d254527732b0112fa3`.
- Focused EEA/locator tests: 33 tests, 100 subtest callbacks, all passed.
- Complete DQI suite: 193 tests, 7,728 subtest callbacks, all passed.
- Expanded independent traces: 11 cases; 10 promised-domain and one
  off-promise; 179 active rounds and 1,291 check batches, all passed.
- No production defect found; no production or test file changed.
- Exactly one file created:
  `docs/research/DQI_P034A_EEA_MATHEMATICAL_INVARIANT_SOURCE_AUDIT.md`.
- No files deleted. Existing untracked work and tracked modifications were
  preserved. No staged changes or commit created.
- P034-B and P035 were not started.

P034-A is complete. The EEA mathematical recurrence is proven at the
abstract level under its stated assumptions; actual source correspondence
remains **PARTIAL** overall and **TEST-SUPPORTED** on the finite cases
reported here.
