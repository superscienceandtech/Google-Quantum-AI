# DQI-P030 — EEA Implementation Correspondence and Syndrome-Domain Audit

## 1. Executive conclusion

**P029's EEA-to-locator theorem corresponds to the live implementation on
the theorem's stated promised domain, subject to the existing primitive and
field contracts.** The controller initializes `(z^70, S, 1, 0, 0, 1)`,
updates the Bézout coefficients by the characteristic-two EEA recurrence,
and P021 selects the final current `t1` coefficient and normalizes its
constant term to one. The 35-round schedule and fixed coefficient windows
match the bounds used by P029.

The theorem does **not** assert that every nonzero tuple accepted by the
controller has an error-vector origin of weight at most 35. P018 accepts
any nonempty tuple of up to 70 GF(2^12) coefficients; P025's public API
accepts a sequence of exactly 70 values. For an input outside the promised
syndrome set, locator construction can reject it. The reproduced
`S(z)=z^35` input does exactly that: the EEA returns a zero remainder and
`t1=z^35`, P021 rejects the zero constant term, and P025 returns
`decoding_failure` with no partial decode payload.

Conversely, an arbitrary source error pattern of weight greater than 35
may produce a syndrome that has a valid weight-at-most-35 explanation.
On successful P025 output, the returned positions and magnitudes form a
bounded-weight witness whose syndrome is verified against the input; that
does not identify the unknown source pattern. Universal rejection of every
syndrome originating from an out-of-radius pattern is therefore neither
established nor a sound syndrome-only requirement.

No P018, P021, or P025 production defect was established in this audit.
**P025 assurance remains PARTIAL**: the hand-derived theorem and source
correspondence are not a machine-checked source-refinement proof, and the
production syndrome domain is not exhaustively tested. An additional
contract limitation remains: P025 maps broad `TypeError`/`ValueError`
exceptions from the pipeline to `decoding_failure`, so some internal
defects expressed with those built-in types can resemble expected
mathematical rejection. `EEAInvariantError` and other runtime exceptions
remain visible.

This audit establishes no quantum circuit, gate-level reversibility,
complete reversible decoder, official verifier compatibility, hardware
execution, or P008 readiness.

## 2. Scope and repository baseline

The audit compared P029's mathematical claim with the current EEA,
normalized-locator, and full-decoder implementations and their relevant
tests. It did not modify or execute INVSQRT code.

| Item | At audit start | At completion |
|---|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` | Same |
| Branch | `feat/dqi-decoder` | `feat/dqi-decoder` |
| HEAD | `a93ba81850d9a017297f65d254527732b0112fa3` | Same |
| Staged changes | None | None |
| Pre-existing tracked modifications | `src/dqi_decoder/iterative_eea.py`, `tests/dqi_decoder/test_iterative_eea.py` | Preserved |
| Pre-existing untracked paths | P020–P029 reports, P020–P027 modules/tests, Python caches, `src/invsqrt_opt/`, and other existing DQI artifacts | Preserved |

Created:

- `docs/research/DQI_P030_EEA_IMPLEMENTATION_CORRESPONDENCE_AUDIT.md`

Modified or deleted:

- None. No production source, test, earlier report, README, dependency, or
  unrelated file was changed.

The P025 report present in this checkout is
`docs/research/DQI_P025_FULL_DECODER_INTEGRATION_REPORT.md`; the alternate
name `DQI_P025_FULL_CLASSICAL_DECODER_INTEGRATION_REPORT.md` is absent.
The branch, HEAD, and pre-existing worktree state were unchanged by this
audit.

## 3. Evidence inspected

### Mathematical specification and audit reports

- `docs/research/DQI_P008_REVERSIBLE_DECODER_SPECIFICATION.md`
- P018–P029 reports, including:
  - `docs/research/DQI_P018_BOUNDED_ITERATIVE_REVERSIBLE_EEA_CONTROLLER_REPORT.md`
  - `docs/research/DQI_P019_INDEPENDENT_ITERATIVE_EEA_AUDIT_REPORT.md`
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

### Current implementation and tests

- `src/dqi_decoder/field.py`
- `src/dqi_decoder/reversible_polynomial.py`
- `src/dqi_decoder/reversible_eea.py`
- `src/dqi_decoder/iterative_eea.py`
- `src/dqi_decoder/locator_polynomial.py`
- `src/dqi_decoder/error_evaluator.py`
- `src/dqi_decoder/error_locations.py`
- `src/dqi_decoder/error_magnitudes.py`
- `src/dqi_decoder/syndrome.py`
- `src/dqi_decoder/full_decoder.py`
- `tests/dqi_decoder/test_iterative_eea.py`
- `tests/dqi_decoder/test_locator_polynomial.py`
- `tests/dqi_decoder/test_full_decoder.py`
- `tests/dqi_decoder/test_p026_independent_audit.py`
- `tests/dqi_decoder/test_p027_assurance_gap_closure.py`

The exact P008 domain statement is in §3.1, lines 103–124; its EEA shape
and stop degree appear in §5.1, lines 218–222. P029's theorem scope and
off-promise counterexample are in §§1, 5, and 7. The live code anchors are
listed inline below using paths and line numbers from the audited checkout.

## 4. Domain contract: theorem versus accepted API inputs

P008 defines the promised syndrome set as

```text
D = { B^T e : e in GF(2^12)^4095 and wt(e) <= 35 }.
```

The syndrome convention is

```text
s_i = sum_(j=0)^4094 e_j alpha^((i+1)j), i=0,...,69,
S(z) = sum_(i=0)^69 s_i z^i.
```

The stated minimum distance 71 makes the weight-at-most-35 representative
unique. The zero vector has zero syndrome and is separately represented by
P020's `ZeroSyndromeTerminal`; the nonzero EEA/locator theorem is not a
claim about that terminal.

| Input class | API accepts it? | What is established |
|---|---:|---|
| Zero promised syndrome | Yes | P020 returns the separate `no_error` terminal; ordinary EEA and locator construction are bypassed. |
| Nonzero syndrome generated by an error vector of weight 1–35 | Yes | P029 proves the mathematical final-`t1` locator relationship under the stated field, syndrome, and code conventions. Source correspondence and selected vectors were audited; exhaustive implementation refinement is not established. |
| Arbitrary 70-element syndrome that is also in `D` | Yes | It has a unique bounded-weight witness under the stated minimum-distance contract. A successful P025 result is checked to provide a bounded-weight witness with exactly the input syndrome. |
| Arbitrary 70-element syndrome outside `D` | Yes, as input shape | No locator theorem applies. It may fail at a stage; P025 does not claim to classify every such input as mathematically undecodable by an independent membership proof. |
| Syndrome from an out-of-radius source pattern that also lies in `D` | Yes | A bounded decoder may return the in-radius witness. This does not recover or prove the unknown source pattern. Rejecting solely because of its hidden source weight would be unsound. |
| Malformed representation or field value | Rejected by P025 validation | Returns `unsupported_input` or `invalid_input` without derived payload. |

P018's direct API accepts an exact tuple of 1–70 field values
(`iterative_eea.py`, `_validate_initial_syndrome`, lines 116–128), whereas
P025 first accepts a non-string `Sequence` of exactly 70 values and copies
it into a validated tuple (`full_decoder.py`, `_validate_syndrome`,
lines 52–82). Thus, the EEA's broad tuple contract and P025's fixed-width
public API are related but not identical.

## 5. EEA-to-locator source correspondence

### 5.1 Initialization, recurrence, and stopping schedule

`iterative_eea.py` sets `EEA_THRESHOLD = 35` and
`EEA_MAX_ROUNDS = 35` (lines 21–22). For each nonzero validated syndrome,
`xor_accumulate_bounded_iterative_eea` initializes the state as

```text
(r0,r1,s0,s1,t0,t1) = (z^70, S, 1, 0, 0, 1)
```

with widths `(71,70,35,35,36,36)`; see the initializer at lines 358–398.
The recurrence is performed by P016 through `_compose_one_round` (lines
166 onward); source preservation, output widths, zero high windows,
bounded-window copying, and replay-to-clear are checked before the new
state is accepted. `_run_bounded_schedule` (lines 274 onward) advances
only while the current divisor degree is at least 35, checks degree
decrease, verifies Bézout identities, and fails with `EEAInvariantError`
if the 35-round schedule has not crossed the threshold.

The zero tuple returns `ZeroSyndromeTerminal` before allocating the EEA
state. The returned `BoundedEEAResult` is a classical trace/result object;
the Python controller is not itself an input-preserving quantum operation.

### 5.2 Final coefficient and normalization

P021's `_validate_eea_result` checks the result type, standard initial
state, threshold and round limit, 35-entry trace shape, active/inactive
control, trace continuity, cleanup flags, final state, degree threshold,
termination reason, and final Bézout identity
(`locator_polynomial.py`, lines 43–135). It validates final `t1` as a
36-coefficient field register, rejects degree above 35, and rejects a zero
constant coefficient.

`xor_accumulate_error_locator` then selects `result.final_state.t1`,
computes the inverse of its constant coefficient, scales all 36 slots, and
XOR-accumulates the normalized polynomial into the caller's target
(`locator_polynomial.py`, lines 137–190). The EEA result is returned
unchanged. This matches P029's theorem conclusion that, on the promised
nonzero domain, final `t1` is a nonzero scalar multiple of the
constant-one locator.

The source validator is not an independent replay proof of every EEA
round: it validates recorded trace shape/metadata and checks the final
Bézout identity. P018's normal execution path itself performs the
transitions and runtime invariants. Neither validation layer is a formal
source-refinement proof of the hand-derived theorem.

### 5.3 Correspondence matrix

| P029 claim | Live implementation | Audit |
|---|---|---|
| Standard pair `(z^70,S)` and six Bézout registers | P018 fixed-width initialization in `iterative_eea.py` | Corresponds |
| Recurrences `s2=s0+q*s1`, `t2=t0+q*t1` over characteristic two | P016 transition called by `_compose_one_round` | Corresponds, conditional on P009/P010/P015/P016 primitive contracts |
| Stop when current remainder is zero or degree `<35` | `_run_bounded_schedule`, 35-round limit | Corresponds |
| Keep only proven low `s`/`t` windows, reject nonzero tails | `_copy_proven_window` and high-window check | Corresponds; runtime fail-visible |
| Final current `t1` is the locator candidate | P021 reads `result.final_state.t1` | Corresponds |
| Normalize locator to constant one | P021 scales by inverse of `t1[0]` | Corresponds when `t1[0] != 0`; otherwise rejects |
| Claim applies to every accepted nonzero tuple | Not a P029 theorem; P018 accepts broader inputs | **Not established and must not be inferred** |

## 6. Off-promise reproduction: `S(z)=z^35`

The exact full-width test input is `(0,)*35 + (1,) + (0,)*34`. It is not
in the promised set: its first 35 syndrome coefficients are all zero but
coefficient 35 is one. For a nonzero error vector of weight at most 35,
the first `t` equations among those first 35 zero syndromes form a
Vandermonde system on distinct nonzero `alpha^j`; they force all `t`
magnitudes to zero. This contradicts the nonzero coefficient at index 35.
This is also the out-of-promise input analyzed by P029.

The live APIs were invoked directly:

1. P018 returns a `BoundedEEAResult` after one active round with
   `termination_reason == "zero_remainder"` and an all-zero final `r1`.
2. Its final `t1` is the padded polynomial `z^35`, so its constant
   coefficient is zero.
3. P021 raises `ValueError` with the zero-constant-term rejection.
4. P025 maps that stage `ValueError` to `decoding_failure`.
5. The result has no error vector, positions, magnitudes, locator, or
   evaluator payload.

This behavior is consistent with the promised-domain theorem and avoids
fabricating a normalized locator for an unsupported input. It is not
evidence that every input outside `D` will fail in the same way.

## 7. Full-decoder input and result semantics

`decode_syndrome` in `full_decoder.py` validates and copies exactly 70
field elements, runs P018, and checks the P020 terminal before continuing.
For a nonzero EEA result it invokes P021, P022, P023, and P024 in order.
It checks preserved inputs, complete locations, the at-most-35 bound,
position and magnitude validity, constructs a fresh 4095-slot error
vector, and recomputes its syndrome before returning `decoded`
(`full_decoder.py`, lines 87–228).

Therefore:

- `decoded` means the implementation produced a candidate error vector of
  weight at most 35 and the production syndrome routine verified exact
  equality with the input syndrome. This is a witness for membership in
  `D` under the implemented syndrome function; it is not evidence about an
  unknown out-of-radius source pattern.
- `no_error` is reserved for the validated zero syndrome terminal.
- `invalid_input` and `unsupported_input` are produced before decoding.
- `decoding_failure` indicates a caught pipeline-stage rejection; it does
  not prove an independent mathematical non-membership result for the
  syndrome.
- `verification_failure` indicates an internal consistency check did not
  match.
- An unexpected exception may propagate; the API does not convert every
  exception to a status result.

P025's pipeline catches `NoErrorLocations`, `NoErrorMagnitudes`,
`TypeError`, and `ValueError` and returns `decoding_failure`
(`full_decoder.py`, lines 199–201). It does not catch
`EEAInvariantError` (a `RuntimeError`) or arbitrary exceptions, consistent
with P027's fail-visible correction. However, the broad built-in
`TypeError`/`ValueError` cases can conflate an expected stage rejection
with an internal programming defect using the same exception class. That
is a known contract limitation; this audit did not change it.

## 8. Test and reproduction evidence

### 8.1 Existing focused regression run

The following actual test modules were loaded into one `unittest` suite:

```text
test_iterative_eea
test_locator_polynomial
test_full_decoder
```

The runner was invoked as:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:tests/dqi_decoder python - <<'PY'
import sys, time, unittest

class CountingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.subtests_run = 0
    def addSubTest(self, test, subtest, err):
        self.subtests_run += 1
        super().addSubTest(test, subtest, err)

suite = unittest.defaultTestLoader.loadTestsFromNames(
    ('test_iterative_eea', 'test_locator_polynomial', 'test_full_decoder')
)
start = time.perf_counter()
result = unittest.TextTestRunner(verbosity=1, resultclass=CountingResult).run(suite)
print(f'Focused P030 regression: tests={result.testsRun}, subtests={result.subtests_run}, failures={len(result.failures)}, errors={len(result.errors)}, skipped={len(result.skipped)}, runtime={time.perf_counter()-start:.3f}s')
sys.exit(not result.wasSuccessful())
PY
```

**Result:** 40 tests, 88 subtests, 0 failures, 0 errors, 0 skipped;
30.070 seconds.

The EEA module includes a test for divisible `S=z^35`, exhaustive
small-field multiround domains, boundary round counts, and cleanup checks.
The locator and full-decoder modules include independent sparse-error
locators, zero-constant rejection, weight-35 decoding, no-partial-result
failures, and output verification. These test cases are not exhaustive over
GF(2^12) syndrome inputs.

### 8.2 Independent one-off reproduction

A separate inline script used test-local carryless polynomial
multiplication/reduction modulo `0x1053`, binary exponentiation, direct
syndrome summation, and a direct product of locator factors
`(1, alpha^position)`. It did not call production field, syndrome, or
locator helpers to derive its expected syndrome or locator. For weights
1, 34, and 35, positions were generated as `j*97 mod 4095` and magnitudes
as `(((j*311) XOR 0xA53) AND 0xFFF)`, with zero replaced by one. It
compared P021's result with the independent locator and checked that P025
returned `decoded` with those sorted positions. It also checked the
zero-syndrome terminal and the `S=z^35` chain described above.

Observed:

| Case | EEA active rounds | Observed |
|---|---:|---|
| Weight 1 deterministic vector | 1 | Locator matches independent product; full decoder returns `decoded` |
| Weight 34 deterministic vector | 34 | Locator matches independent product; full decoder returns `decoded` |
| Weight 35 deterministic vector | 35 | Locator matches independent product; full decoder returns `decoded` |
| `S=z^35` | 1 | EEA zero remainder; P021 zero-constant `ValueError`; P025 `decoding_failure`, no partial payload |
| Zero syndrome | 0 | Separate P020 terminal; P025 `no_error` |

These are five deterministic reproductions, not exhaustive tests. The
standalone comparison independently checked locator coefficients and
decoded positions for the three sparse vectors; its own assertions did not
independently compare every recovered magnitude. The focused existing
test suite and P026/P027 reports provide additional sampled magnitude
coverage, but not a proof over the production domain. The local oracle
shares the stipulated field modulus, polynomial-basis encoding,
`alpha=2`, syndrome exponent origin, and low-degree-first convention; it
independently computes from those assumptions rather than independently
establishing them.

### 8.3 Scope not run

No complete DQI suite, P005–P029 regression suite, formal prover, official
verifier, quantum SDK, circuit simulator, or hardware run was performed
for P030. Prior P026/P027 test totals are historical evidence, not P030
test results. No separate `py_compile` command was run; importing and
executing the focused modules exercised their syntax. `git diff --check`
and an explicit trailing-whitespace check on this new report were run
after authoring.

## 9. Finding disposition and remaining gaps

| Finding | Disposition |
|---|---|
| EEA initialization, bounded recurrence, and final `t1` differ from P029 theorem | No discrepancy found on inspected source path. |
| P029 is read as applying to every EEA-accepted nonzero tuple | Incorrect scope; theorem applies to promised nonzero error-generated syndromes of weight at most 35. |
| P021 normalizes unsupported zero-constant `t1` | It rejects explicitly; reproduced with `S=z^35`. |
| P025 should reject every syndrome from every source pattern of weight above 35 | Not justified; a syndrome can have a supported bounded-weight explanation, and the decoder sees only the syndrome. |
| P025 `decoding_failure` proves syndrome is outside the promised set | Not established; stage failure is not an independent membership proof. |
| Built-in `TypeError`/`ValueError` catches distinguish all expected rejection from defects | Not guaranteed. Existing behavior is retained; no concrete misclassification was reproduced in this audit. |
| Overall P025 assurance | **PARTIAL**. The theorem/source correspondence is plausible and tested on selected vectors, but not machine-checked or exhaustive over GF(2^12). |

No P018/P021/P025 production or API change is recommended by this audit.
The P029 hand proof remains an important mathematical dependency, but it
does not establish an implementation refinement proof or any circuit
property.

## 10. Next dependency recommendation

Before any later phase claims universal implementation correctness:

1. Keep the promised set `D` explicit in API documentation and tests, and
   describe arbitrary-syndrome outcomes as candidate search/verification,
   not as universal in-radius membership classification.
2. If callers need a stable distinction between “no bounded candidate”
   and internal stage defects, define narrow typed stage exceptions and
   replace broad built-in exception classification only with compatibility
   review and focused tests.
3. Obtain stronger source-level assurance for P018's transition and P021's
   accepted-result validation, or clearly retain PARTIAL assurance.
4. Preserve separate evidence for the classical register model and any
   future quantum/circuit implementation; none can be inferred from this
   audit.

## 11. Validation and final state

| Check | Result |
|---|---|
| Focused EEA/locator/full-decoder tests | 40 tests, 88 subtests; 0 failures, 0 errors, 0 skipped; 30.070 s |
| Independent deterministic reproductions | 5 cases; all assertions passed |
| Branch and HEAD | `feat/dqi-decoder`, `a93ba81850d9a017297f65d254527732b0112fa3` |
| Existing staged paths | None |
| Existing tracked modifications | `src/dqi_decoder/iterative_eea.py`, `tests/dqi_decoder/test_iterative_eea.py`; preserved |
| Existing unrelated/untracked artifacts | Preserved; no cleanup or deletion performed |
| New/modified/deleted files | One report created; no existing files modified or deleted |

The P025 assurance recommendation remains **PARTIAL**. The main remaining
blockers are lack of formal source refinement, lack of exhaustive
GF(2^12) promised-domain validation, and the broad typed-exception
classification limitation. No P031 work was started.
