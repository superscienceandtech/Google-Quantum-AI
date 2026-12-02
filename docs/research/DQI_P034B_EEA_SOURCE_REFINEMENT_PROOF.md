# P034-B — EEA Source-Refinement Proof and Implementation Correspondence

## 1. Executive conclusion

**Conclusion: CONDITIONAL source-refinement proof for the bounded classical
Python register model; no machine-checked proof.** The current P018
controller's state registers refine the abstract thresholded polynomial EEA
state when (1) the GF(2^12) and polynomial primitives satisfy their declared
contracts, (2) the six-register state begins in the standard initialization,
and (3) the invariant-derived coefficient windows hold. Under those
conditions, a successful active source round computes the abstract quotient,
remainder, and both Bézout updates, then transfers a complete padded next
state without dropping a significant coefficient.

The abstract recurrence and its Bézout invariant are **PROVEN** by induction.
The source-level claim is **CONDITIONAL**, because it depends on arithmetic
helper contracts and the field/code assumptions rather than a machine-checked
proof of those implementations. Independent production-field traces are
**TEST-SUPPORTED**, not a universal proof. This report does not prove a
quantum circuit, gate-level reversibility, or the complete decoder.

The 35-round schedule terminates below degree 35 for every accepted nonzero
syndrome tuple if polynomial division is correct. The stronger promised-domain
claim—that a nonzero error-generated syndrome reaches a *nonzero* terminal
remainder and that final `t1` is a valid locator candidate—also requires the
P029 Vandermonde and minimum-denominator arguments. The terminal degree check
alone is insufficient: the accepted, off-promise input `S(z)=z^35` ends at
zero remainder with `t1=z^35`, which has zero constant coefficient.

## 2. Scope, baseline, and evidence

This audit addresses one-round and bounded-loop refinement only. It does not
re-audit the complete decoder or claim that a Python cleanup operation is
quantum uncomputation.

| Item | Observed baseline |
|---|---|
| Repository | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` |
| Branch | `feat/dqi-decoder` |
| HEAD | `a93ba81850d9a017297f65d254527732b0112fa3` |
| Staged changes | None |
| Pre-existing tracked modifications | `src/dqi_decoder/iterative_eea.py`, `tests/dqi_decoder/test_iterative_eea.py` |
| Pre-existing untracked work | P020–P034A reports, P020–P033 implementations/tests, caches, `src/invsqrt_opt/`, and other existing DQI artifacts |

The tracked modifications and every pre-existing untracked path were treated
as user-owned and left untouched. No branch or Git-history operation was
performed.

The complete P034-A report and the relevant P014, P017, P018, P029, P030,
P032, and P033 reports were inspected. P015/P016 reports were also consulted
for their division and single-step contracts. Primary live evidence inspected:

- `src/dqi_decoder/iterative_eea.py`
- `src/dqi_decoder/reversible_eea.py`
- `src/dqi_decoder/reversible_division.py`
- `src/dqi_decoder/reversible_polynomial.py`
- `src/dqi_decoder/reversible_primitives.py`
- `src/dqi_decoder/field.py`
- `src/dqi_decoder/polynomial.py`
- `tests/dqi_decoder/test_iterative_eea.py`
- `tests/dqi_decoder/test_reversible_eea.py`
- `tests/dqi_decoder/test_reversible_division.py`
- `tests/dqi_decoder/test_p033_production_field_validation.py`

The public controller entry point is
`xor_accumulate_bounded_iterative_eea(syndrome: PolynomialRegister) ->
BoundedEEAResult | ZeroSyndromeTerminal`
(`iterative_eea.py:358-397`). Each active round calls
`xor_accumulate_capacity_aware_eea_transition` (`reversible_eea.py:307-424`),
which calls the default P015 operation
`xor_accumulate_polynomial_division` (`reversible_division.py:281-366`).

Relevant historical findings reconcile as follows:

| Report | Finding used here |
|---|---|
| P014 | For the standard initialization and threshold 35, `r` fits 71/70 slots, significant `s` and `t` support fits 35/36 slots, and at most 35 divisions are active. It distinguishes support bounds from declared-width convolution buffers. |
| P017 | Raw P016 `s2`/`t2` outputs do not fit as next inputs. Composition requires retaining full outputs, proving their high tails zero, copying low windows to a fresh bank, then clearing the full targets. |
| P018 | The live controller implements that bounded classical composition and its trace/runtime checks; its prior PASS does not establish a gate-level circuit or a universal formal proof. |
| P029 | The promised nonzero domain has the Vandermonde nonzero-remainder argument and final-`t1` locator theorem; both are conditional on stated field, syndrome, and code conventions. |
| P030/P032 | Source correspondence and full decoder assurance remained partial; arbitrary accepted tuples are not all promised syndromes. |
| P033 | Its reference arithmetic and EEA are independently implemented for finite differential tests; those tests strengthen evidence but do not establish universal source refinement. |
| P034-A | Abstract Bézout invariance was proved by induction; universal Python source refinement remained the open proof gap. |

### P033 attachment reconciliation

The attached P033 report snapshot and the live repository report
`docs/research/DQI_P033_PRODUCTION_FIELD_DIFFERENTIAL_VALIDATION_REPORT.md`
have the same SHA-256 (`cb0c924c36209a858311569f70366f564f6ff99e6cc5c76905e73cb978182c3b`)
and are byte-identical. P033 therefore established the following EEA-specific
finite evidence:

- five EEA inputs: weights 1, 17, and 35; `S(z)=z^35`; and a deterministic
  dense 70-coefficient tuple;
- independent quotient, remainder, `s2`, `t2`, and final-six-register
  comparisons at every active P033 EEA step;
- 15 end-to-end patterns covering zero and two patterns each at weights
  1, 2, 3, 10, 17, 34, and 35;
- independent P033 end-to-end syndrome, locator, evaluator, root,
  magnitude, error-vector, and final-syndrome reconstruction checks.

P033 did **not** add weights 2 and 34 to its committed five-case EEA trace
comparison. The P034-B table below is therefore not a restatement of P033's
committed unittest coverage: it records a separate ephemeral P034-B harness
that reused P033's independent reference functions to add both P034-A's
requested weight-2 and weight-34 cases. P033's weight-35, weight-17,
weight-1, off-promise, and dense-tuple evidence remains the repository
recorded P033 evidence.

## 3. Assumptions and representation relation

Assumptions for the conditional source theorem:

1. Field elements use the documented polynomial basis for GF(2^12), with
   modulus `0x1053`, and the modulus is irreducible. `field.py` implements
   addition by XOR, multiplication/reduction, and nonzero inversion
   (`field.py:3-8,11-48,70-74`). P028 records a hand-checked irreducibility
   argument; this report does not provide a proof-assistant certificate.
2. The P009 field primitives and P010 polynomial add/multiply operations
   satisfy their declared XOR-accumulation relations. Polynomial coefficients
   are low-degree first; the classical `polynomial.py` normalizes high zeroes
   and uses `()` for zero, whereas fixed-width register APIs use nonempty
   tuples and an all-zero tuple for zero (`polynomial.py:10-20`,
   `reversible_polynomial.py:10-80`).
3. Polynomial long division is called only with nonzero divisor. For the
   controller, the current remainder is nonzero and has effective degree at
   least 35 on every active round.
4. The promised-domain theorem additionally assumes the P008 syndrome
   convention and distinct nonzero evaluation points stated in P029. That
   promise is not a property enforced by the EEA input validator.

Let `canon(v)` remove trailing high-degree zero coefficients from a
fixed-width tuple, with `canon((0,...,0))=()`. Let `pad(p,w)` append zeroes
to canonical polynomial `p` to exactly `w` slots. The refinement relation
requires each source register to equal `pad` of its corresponding abstract
polynomial at the stated width. Therefore the source represents the complete
polynomial, not only a selected coefficient window, whenever the width bound
and high-zero conditions below hold.

The abstract state at round index `i` is

```text
A_i = (r[i-1], r[i], s[i-1], s[i], t[i-1], t[i]).
```

The concrete `EEAState` relation is:

| Abstract polynomial | Concrete field | Fixed width | Significant support / padding condition |
|---|---|---:|---|
| `r[i-1]` | `EEAState.r0` | 71 | Complete; degree at most 70. Initially `z^70`; later it is a prior remainder. Padded high slots are zero. |
| `r[i]` | `EEAState.r1` | 70 | Complete; degree at most 69. Initially the validated syndrome; later the 69-slot remainder is padded to 70. |
| `s[i-1]` | `EEAState.s0` | 35 | Complete when degree is at most 34; high slots zero. Initially `1`. |
| `s[i]` | `EEAState.s1` | 35 | Complete when degree is at most 34; high slots zero. Initially `0`. |
| `t[i-1]` | `EEAState.t0` | 36 | Complete when degree is at most 35; high slots zero. Initially `0`. |
| `t[i]` | `EEAState.t1` | 36 | Complete when degree is at most 35; high slots zero. Initially `1`. |

The initial source state is `(z^70,S,1,0,0,1)` with tuple widths
`(71,70,35,35,36,36)`. `_validate_initial_syndrome` accepts a nonempty tuple
of at most 70 field values and pads it to 70; the zero tuple is routed to a
separate terminal before EEA state allocation
(`iterative_eea.py:116-131,358-389`). It does **not** certify that a nonzero
tuple belongs to the P029 promised set.

## 4. Abstract EEA machine

Set

```text
r[-1] = A = z^70        r[0] = B = S
s[-1] = 1               s[0] = 0
t[-1] = 0               t[0] = 1.
```

For an active state, require `r[i] != 0` and define exact polynomial
division:

```text
q[i]   = quo(r[i-1], r[i])
r[i+1] = rem(r[i-1], r[i])
r[i-1] = q[i] r[i] + r[i+1]
r[i+1] = 0 or deg(r[i+1]) < deg(r[i]).
```

Update the Bézout coefficients by

```text
s[i+1] = s[i-1] + q[i] s[i]
t[i+1] = t[i-1] + q[i] t[i].
```

All additions are over characteristic two, so the usual division relation
`r[i-1] = q[i]r[i] - r[i+1]` is the same relation with `+`. If `r[i]=0`,
the recurrence is undefined and the abstract machine is terminal; no
division by zero is permitted. The bounded machine also terminates when
`deg(r[i]) < 35`.

The base identities are
`r[-1]=s[-1]A+t[-1]B=A` and
`r[0]=s[0]A+t[0]B=B`. If both identities hold at round `i`, then

```text
s[i+1]A + t[i+1]B
 = (s[i-1]A+t[i-1]B) + q[i](s[i]A+t[i]B)
 = r[i-1] + q[i]r[i]
 = r[i+1].
```

The shifted state also retains the old identity for `r[i]`. This proves
both adjacent Bézout identities by induction, assuming exact division and
field-polynomial arithmetic.

## 5. One-round source correspondence

In `_compose_one_round`, the controller passes the six source registers to
`xor_accumulate_capacity_aware_eea_transition` with zero targets:
`q` width `len(r0)=71`, remainder width `max(1,len(r1)-1)=69`, and full
declared-width Bézout target widths 105/106
(`iterative_eea.py:166-206`; `reversible_eea.py:19-28,101-110`).
P016 returns the unchanged six input tuples plus four XOR-accumulated
outputs. The controller checks source equality and output widths, rejects
nonzero high coefficient tails, and transfers to a fresh tuple bank as
`(r1,r2,s1,s2,t1,t2)` (`iterative_eea.py:207-272`).

| Obligation | Required invariant | Evidence | Classification | Remaining gap |
|---|---|---|---|---|
| A. Quotient correctness | `q = quo(r0,r1)` | P015 initializes a working remainder, inverts the nonzero leading divisor coefficient, scans shifts from high to low, cancels each possible leading term, and accumulates the factor at that quotient slot (`reversible_division.py:93-190`). P033 independently computes expected long division (`test_p033_production_field_validation.py:48-140,120-139`). | CONDITIONAL | Hand proof assumes production multiply/inverse/add implement GF(2^12) and polynomial operations as specified. |
| B. Remainder correctness | `r0=q*r1+r2`, with `r2=0` or `deg(r2)<deg(r1)` | P015 checks no nonzero remainder coefficient lies beyond its exact target; its descending cancellation loop establishes the division identity and remainder-degree condition. P016 independently checks reconstruction at full product width (`reversible_division.py:139-197`; `reversible_eea.py:112-156`). | CONDITIONAL | No machine-checked proof of P009/P010/P015 arithmetic. |
| C. Bézout updates | `s2=s0+q*s1`, `t2=t0+q*t1` | P016 computes both full-width products and additions using P010 operations (`reversible_eea.py:158-183`). The inductive derivation in §4 preserves both identities. | CONDITIONAL | Depends on exact P010 convolution/add semantics and the field contract. |
| D. Register transfer | Destination equals padded `(r1,r2,s1,s2,t1,t2)` | `_fresh_copy` pads remainder/state registers; `_copy_proven_window` refuses a short input or any nonzero discarded tail. The next state is constructed only after `high_windows_zero` succeeds (`iterative_eea.py:91-114,203-239`). | CONDITIONAL | Conditional on the degree bounds in §6; runtime checks reject a violated bound rather than establishing it. |
| E. Source preservation | All six source values remain available and unchanged through the active step | Register APIs validate to tuples; the transition returns its validated input tuple values, and the controller compares returned inputs with `source`. Tuple immutability and the source-only helper operations preserve the values (`reversible_eea.py:365-424`; `iterative_eea.py:193-202`). | PROVEN | This is Python tuple/value preservation, not quantum coherence or alias/wire preservation. |
| F. Temporary cleanup | P016's modeled scratch and the four output targets return to zero after replay | P016 reverses its computed outputs/scratch and checks scratch is all zero. `_compose_one_round` reapplies the transition into the full outputs and raises if any returned target remains nonzero (`reversible_eea.py:190-239,417-424`; `iterative_eea.py:225-240`). | CONDITIONAL | Establishes only the classical/Python XOR model under helper contracts. Actual reversible uncomputation, ancillas, control state, phases, and gates are UNPROVEN. |
| G. Capacity safety | No quotient, product, remainder, or coefficient is truncated | Exact widths and mathematical support bounds in §6; P010 multiplication requires full declared convolution width, while the controller checks high windows before copying. | CONDITIONAL | Depends on the standard initialized-state invariant and primitive contracts; P016 alone accepts arbitrary bounded registers without those invariants. |

P015's source is a fixed descending-shift long-division algorithm. For each
shift, the factor is the current high remainder coefficient times the
inverse leading coefficient; multiplying that factor by the divisor cancels
the current leading term. The current remainder and quotient are copied to
fresh scratch before update. Reversing those same XOR operations in reverse
dependency order clears the modeled scratch. This is a source-level
algorithm argument, not verification of compiled reversible gates.

## 6. Capacity and bounded-window proof

Let `m=deg(A)=70`, `n=deg(B)<=69`, and, for an active division,
`p=deg(r[i-1])`, `d=deg(r[i])`. Then `35<=d<p<=70`; therefore

```text
deg(q[i]) = p-d <= 35.
```

The quotient's significant support is at most 36 coefficients, while P015
and P016 deliberately allocate 71 declared quotient slots. The extra slots
are zero padding; using a full-width quotient is necessary for the generic
P015 API and does not truncate.

The standard coefficient initialization and quotient-degree telescoping
give the next coefficient bounds. For every state after the first update,
the nonzero coefficient degrees satisfy

```text
deg(s[i]) = n - deg(r[i-1])
deg(t[i]) = 70 - deg(r[i-1]).
```

For `s[0]=0`, the first equality is not applied; `s[1]=1` is the base case.
The `t` equality includes `t[0]=1` because `r[-1]=z^70`. At a later active
round, `deg(q[i])=deg(r[i-1])-deg(r[i])`; hence `q[i]s[i]` has degree
`n-deg(r[i])` and `q[i]t[i]` has degree `70-deg(r[i])`. The preceding
coefficient terms have strictly lower degree because the earlier nonzero
remainders had strictly greater degree. Thus they cannot cancel those
leading terms. At the first active round, `s[1]=1` and `t[1]=q[0]`
satisfy the same identities directly.

Consequently, the next coefficient bounds are:

```text
deg(s[i+1]) <= n-d <= 69-35 = 34
deg(t[i+1]) <= 70-d <= 70-35 = 35.
```

Zero coefficients trivially fit. Thus 35/36-slot state windows contain
every significant `s`/`t` coefficient on the standard initialized
threshold domain.

Declared widths must not be confused with those support bounds:

| Intermediate or destination | Declared width used by source | Derivation / safety |
|---|---:|---|
| P015 quotient and its per-shift copies | 71 | Exactly `len(r0)`; greater than the 36-slot support bound but safe. |
| P015 working remainder and per-shift copies | 71 | Dividend-width scratch; each active shift is canceled in place by XOR into a fresh copy. |
| P015 output remainder | 69 | `max(1,len(r1)-1)`; a remainder of degree below active `deg(r1)<=69` fits. |
| P016 identity product `q*r1` | 140 | `71+70-1`; full declared convolution, even though its meaningful support is at most 71 coefficients. |
| P016 identity reconstruction | 140 | Maximum of the 140-slot product, 71-slot `r0`, and remainder width. |
| P016 `q*s1` product and `s2` target | 105 | `71+35-1`; full convolution, with invariant-proven nonzero support at most 35 slots. |
| P016 `q*t1` product and `t2` target | 106 | `71+36-1`; full convolution, with invariant-proven nonzero support at most 36 slots. |
| Next state | `(71,70,35,35,36,36)` | `r1` is padded to 71 as new `r0`; the 69-slot remainder is padded to 70; coefficient updates transfer only after high-tail checks. |

At maximum active divisor degree-window bounds, P015's static-shift
schedule uses at most `70-35+1=36` shifts. Its Python scratch allocation
is 71 initial remainder slots, 71 initial quotient slots, one inverse
slot, and per shift one factor plus 71 quotient-copy and 71 remainder-copy
slots: at most `143 + 36*143 = 5,291` integer scratch slots. P016's eight
named full-width scratch registers have widths
`71+69+140+140+105+105+106+106 = 842` slots. These are source/model
storage bounds only; they are not qubit or quantum-ancilla counts.

The controller allocates the full 105/106 outputs and never narrows them
in place. It first verifies that `s2[35:]` and `t2[36:]` are zero, copies
the low windows into a fresh state, then reapplies P016 with the complete
outputs as XOR targets and verifies they clear (`iterative_eea.py:166-240`).
The high coefficients are therefore either proven zero and runtime-checked,
or the controller raises `EEAInvariantError`; they are not silently
discarded.

## 7. Bounded schedule and termination

`_run_bounded_schedule` makes exactly 35 schedule slots. A slot is active
only when the current remainder is nonzero and has degree at least 35;
otherwise it appends an explicit inactive trace entry with the same source
and destination state. After every active transition it checks the Bézout
state, and after the schedule it raises if the current degree is still at
least 35 (`iterative_eea.py:274-356`).

For any accepted nonzero tuple, the initial degree is at most 69. Each
active division strictly lowers the degree of the next nonzero remainder,
so no more than 35 active divisions can occur before zero or degree at most
34. This is a bounded schedule proof for the accepted tuple shape,
conditional on P015 division correctness; it is not a locator theorem for
arbitrary tuples. The zero tuple is handled separately by
`ZeroSyndromeTerminal`, not by division.

On the P029 promised nonzero domain, a zero remainder while the active
divisor has degree at least 35 would imply
`deg(gcd(z^70,S))>=35`. Since `z^70` has only the root factor `z`, this
implies the first 35 syndrome coefficients vanish. For an error pattern of
weight `w<=35`, its first `w` syndrome equations are a Vandermonde system
on distinct nonzero `X_j=alpha^j`, with an additional nonzero column
factor `X_j`. It is nonsingular and would force every error magnitude to
zero, contradicting a nonzero pattern. Therefore promised nonzero inputs
reach a nonzero remainder below threshold; this uses the P008/P029
syndrome and field assumptions.

The final degree condition alone does not ensure a locator. P029's
unimodular/minimum-denominator argument is needed to show the terminal
current `t1` is a nonzero scalar multiple of the normalized locator on
the promised nonzero domain. Separately, `S(z)=z^35` is accepted by the
tuple-shape API but off-promise: it divides `z^70` exactly, yields zero
remainder and final `t1=z^35`, and is rejected later because `t1[0]=0`.
No promised-domain statement is extended to arbitrary nonzero tuples.

## 8. Independent verification evidence

The P033 oracle is independent of the production polynomial arithmetic for
expected values: `_ref_multiply` uses carryless integer multiplication and
explicit reduction by `0x1053`; `_ref_divide_polynomials` performs its own
leading-term cancellation; `_reference_eea` calculates the recurrence
itself (`test_p033_production_field_validation.py:48-140,232-279`).
It shares the documented field modulus, polynomial basis, syndrome
convention, and coefficient order as assumptions.

An ephemeral verification harness reused those P033 reference functions
and generated two deterministic patterns for each requested weight, with
seeds `0xD033` and `0xD134`. For each case it compared every active
quotient, remainder, `s2`, `t2`, both Bézout identities, the quotient and
remainder relations, fixed-width transfer, full 105/106 output tails,
cleanup replay, inactive-round behavior, and final state. The P016 full
outputs were directly requested and compared against the independent
oracle; zero high windows and replay-to-zero were checked. The off-promise
case was run separately.

| Input set | Cases | Active rounds | High-tail checks | Transfers / cleanups | Result |
|---|---:|---:|---:|---:|---|
| Weight 1, two seeds | 2 | 2 | 4 | 2 / 2 | Pass |
| Weight 2, two seeds | 2 | 4 | 8 | 4 / 4 | Pass |
| Weight 17, two seeds | 2 | 34 | 68 | 34 / 34 | Pass |
| Weight 34, two seeds | 2 | 68 | 136 | 68 / 68 | Pass |
| Weight 35, two seeds | 2 | 70 | 140 | 70 / 70 | Pass |
| **Promised-domain total** | **10** | **178** | **356** | **178 / 178** | **Pass, TEST-SUPPORTED** |
| Off-promise `S=z^35` | 1 | 1 | Kept separate | 1 / 1 | Expected zero-remainder terminal; excluded from theorem |

The existing small-field iterative tests exhaustively enumerate 65,191
ordered input pairs across GF(2²), GF(2³), and GF(2⁴), under their declared
two-coefficient, threshold-1 test domain (`test_iterative_eea.py:380-482`).
The existing production-field boundary test exercises 35 rounds, 71/70/35/36
state widths, full outputs, and final degree 34
(`test_iterative_eea.py:515-594`). Those reduced-field enumerations do not
prove the GF(2^12) implementation universally.

## 9. Reproduced tests and static checks

Focused EEA/locator command:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python - <<'PY'
import sys, time, unittest
class CountingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.subtests_run = 0
    def addSubTest(self, test, subtest, err):
        self.subtests_run += 1
        super().addSubTest(test, subtest, err)
suite = unittest.TestSuite()
loader = unittest.defaultTestLoader
for pattern in ('test_iterative_eea.py', 'test_reversible_eea.py', 'test_locator_polynomial.py'):
    suite.addTests(loader.discover('tests/dqi_decoder', pattern=pattern))
start = time.perf_counter()
result = unittest.TextTestRunner(verbosity=1, resultclass=CountingResult).run(suite)
print(f'FOCUSED: tests={result.testsRun}, subtests={result.subtests_run}, failures={len(result.failures)}, errors={len(result.errors)}, skipped={len(result.skipped)}, runtime={time.perf_counter()-start:.3f}s')
sys.exit(not result.wasSuccessful())
PY
```

Result: **33 tests, 100 subtest callbacks, 0 failures, 0 errors, 0 skips;
45.186 seconds.** No warnings were observed.

Complete DQI suite command:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python - <<'PY'
import sys, time, unittest
class CountingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.subtests_run = 0
    def addSubTest(self, test, subtest, err):
        self.subtests_run += 1
        super().addSubTest(test, subtest, err)
suite = unittest.defaultTestLoader.discover('tests/dqi_decoder', pattern='test_*.py')
start = time.perf_counter()
result = unittest.TextTestRunner(verbosity=1, resultclass=CountingResult).run(suite)
print(f'FULL DQI: tests={result.testsRun}, subtests={result.subtests_run}, failures={len(result.failures)}, errors={len(result.errors)}, skipped={len(result.skipped)}, runtime={time.perf_counter()-start:.3f}s')
sys.exit(not result.wasSuccessful())
PY
```

Result: **193 tests, 7,728 subtest callbacks, 0 failures, 0 errors, 0 skips;
189.934 seconds.** No warnings were observed. An AST syntax check passed
for five Python source/test files (`iterative_eea.py`, `reversible_eea.py`,
`reversible_division.py`, `test_iterative_eea.py`, and the P033 oracle test).

## 10. Classical versus quantum assurance boundary

1. **Abstract polynomial EEA:** Bézout identities and degree-decreasing
   recurrence are PROVEN by the induction and exact division assumptions.
2. **Python bounded controller:** Its source correspondence is CONDITIONAL
   on the arithmetic contracts and degree-window invariant; finite
   production traces are TEST-SUPPORTED.
3. **Classical register model:** Tuple values, full-width XOR accumulation,
   fresh-state transfer, and checked temporary clearing are CONDITIONAL on
   the same operations. This is not a proof of a quantum implementation.
4. **Quantum gate-level implementation:** No EEA circuit, gate
   decomposition, coherent control, wire aliasing, phase behavior, or
   ancilla lifecycle was implemented or verified; **BLOCKED / out of scope**.
5. **Verified quantum circuit equivalence:** No circuit equivalence
   certificate or verifier result exists; **BLOCKED / out of scope**.

## 11. Unresolved obligations and final classification

| Claim | Classification | Boundary |
|---|---|---|
| Abstract EEA recurrence preserves both Bézout identities | **PROVEN** | Hand proof under exact field-polynomial division. |
| Fixed-width state relation and bounded transfer on standard states | **CONDITIONAL** | Degree bounds plus P015/P016/P010 contracts; not machine checked. |
| One-round quotient, remainder, and Bézout outputs | **CONDITIONAL** | Source algorithm and checks support the contracts; arithmetic primitive refinement is not formally certified. |
| 35-round threshold termination for accepted nonzero tuple shapes | **CONDITIONAL** | Strict division degree decrease; no locator semantics for arbitrary tuples. |
| Nonzero promised-domain terminal and locator candidate | **PROVEN** | P029 mathematical theorem under the P008 field/code/syndrome assumptions; not a universal statement about accepted tuples. |
| Current source matches the independent recurrence on the tested vectors | **TEST-SUPPORTED** | 10 promised traces plus separate `S=z^35`; finite evidence. |
| Complete Python source refinement for all promised GF(2^12) inputs | **CONDITIONAL** | Hand proof closes the recurrence/transfer argument assuming primitive contracts; there is no machine-checked proof artifact. |
| Quantum circuit correctness/reversibility or full decoder correctness | **BLOCKED / PARTIAL** | Not established by this scope; full decoder assurance remains PARTIAL. |

The missing formalization boundary is explicit: prove or machine-check
`field.py`/P009 primitive correctness against the documented GF(2^12)
model, P010 full-width add/multiply relations, and P015 division's
compute/accumulate/uncompute relation; then compose those lemmas with the
controller's fixed-width state invariant. No defect was independently
reproduced. No production source or existing test was changed.

## 12. Recommended next research step

P034-C should narrowly formalize the primitive-to-controller refinement
boundary: define canonical polynomial semantics for fixed-width tuples,
prove P009/P010/P015 operation contracts and capacities, then discharge the
P016/P018 one-round and loop obligations against those contracts. Keep
arbitrary accepted tuples distinct from the P029 promised set. Any quantum
circuit or gate-level proof should be a separate phase with an explicit
wire/ancilla/control model.

## 13. Validation and preservation result

- Created exactly `docs/research/DQI_P034B_EEA_SOURCE_REFINEMENT_PROOF.md`.
- No existing file was modified or deleted; no source or test was changed.
- No dependency was added.
- No files were staged and no commit was created.
- Branch and HEAD were not changed.
- P034-C, P035, and quantum-circuit work were not started.
