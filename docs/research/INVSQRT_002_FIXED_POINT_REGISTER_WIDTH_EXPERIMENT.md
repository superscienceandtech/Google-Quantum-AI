# INVSQRT-002 — Fixed-Point Register-Width Experiment

## 1. Executive summary

**Outcome: scalar storage-width screening passed on the deterministic test
corpus; candidate arithmetic and circuit acceptance remain unverified.**

This experiment tests three register-width proposals motivated by the P017
full-domain range analysis. It leaves the baseline implementation and default
precision unchanged. Candidate words retain the baseline binary-point scaling
and are checked for exact unsigned fit. On the 387-input experiment corpus,
all candidate words fit, so their represented values and reported phase
numerators equal the baseline values. Baseline and candidate phase errors
against the independent Decimal oracle are therefore identical.

This is a **representation-fit experiment**, not an implementation of a
second fixed-point arithmetic pipeline. Candidate outputs are conditionally
reused from the baseline only after every candidate word fits exactly. The
experiment does not independently recompute Horner, multiplication, Newton,
or phase arithmetic with altered physical registers. It supports further
classical investigation; it does not establish reversible-circuit
correspondence, quantum-resource savings, official verifier acceptance, or a
score improvement.

## 2. Hypothesis and scope

**Hypothesis:** For the valid benchmark domain, selected nonnegative
fixed-point intermediate words can omit P017-observed leading zero bits while
retaining their integer values and original scale.

The candidate set is deliberately small:

| Candidate | Narrowed words | Selected baseline bits | Selected candidate bits | Difference |
|---|---|---:|---:|---:|
| C01 — coefficient words | `coefficient_c1`, `coefficient_c2`, `coefficient_c3` | 51 | 47 | 4 |
| C02 — coefficients and Horner | C01 plus `horner_r1`, `horner_r2` | 85 | 79 | 6 |
| C03 — coefficients, Horner, product | C02 plus `mantissa_product` | 115 | 108 | 7 |

These totals sum only the named scalar words. They are **not** circuit-register,
qubit, gate, or resource counts.

## 3. Repository state and evidence sources

The mandatory preflight was completed before editing:

| Item | Observed |
|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` |
| Branch | `feat/invsqrt-optimization` |
| HEAD | `44f81ae566c71b5353ef98dcd0a0a31dd4613d55` |
| Upstream | `origin/feat/invsqrt-optimization`, 0 ahead / 0 behind |
| Staged or tracked changes before work | None |
| Existing untracked work | DQI/cache paths and the INVSQRT-001 audit report; preserved |

The experiment reuses the unchanged baseline in
[`fixed_point.py`](../../src/invsqrt_opt/fixed_point.py), the independent
Decimal phase oracle in
[`reference_math.py`](../../src/invsqrt_opt/reference_math.py), the benchmark
contract in [`contract.py`](../../src/invsqrt_opt/contract.py), the C01 input
boundary generator, and P017's range analysis and report. It does not change
the default precision, reference mathematics, verifier, or dependency
manifests.

## 4. Baseline representation

### 4.1 Widths, scale, and signedness

The source-defined default `FixedPointPrecision` is:

| Parameter | Value | Meaning in the baseline |
|---|---:|---|
| `delta_bits` | 14 | Number of retained delta terms |
| `coef_bits` | 17 | Coefficient/Horner fractional scale and source register limit |
| `square_bits` | 28 | Square fractional width and register limit |
| `product_bits` | 28 | Product fractional width |
| `result_bits` | 29 | Result fractional width before denormalization |
| Phase numerator | 40 bits | `result_bits + n_p + 1`, with `n_p = 10` |

The model's intermediate values are nonnegative unsigned integers on the
valid input domain. The fractional scale is separate from the observed
unsigned storage width: coefficient and Horner values use scale `2^17`;
the square and mantissa product use `2^28`; the pre-denormalized result uses
`2^29`; and the phase numerator uses `2^40`.

The product register is explicitly bounded by `product_bits + 2`, or 30
bits. The result multiplication uses `result_bits + 1`, or 30 bits, before
the shift-pair denormalization. The final phase is stored as an integer
numerator over `2^40`.

### 4.2 Arithmetic and failure behavior

- Coefficients are formed by source-defined binary64 operations followed by
  Python `round`, including ties-to-even behavior.
- Multiplier rows shift or right-shift individual partial products according
  to the requested fractional scale, then accumulate. Right shifts discard
  low bits; the model does not add rounding compensation.
- Horner stages subtract the truncated product from the next coefficient.
  The baseline checks that the intermediate is positive and fits its
  17-bit register.
- Square, product, result, and denormalized output widths are checked. The
  model raises `OverflowError` rather than silently wrapping.
- The baseline emulator rejects non-default precision values. No existing
  baseline operation or default setting was changed to enable candidates.

### 4.3 Candidate representation

Every candidate preserves the existing scale and only reduces the unsigned
storage width:

| Word | Baseline width | Candidate width | Fractional bits retained | P017 observed maximum |
|---|---:|---:|---:|---:|
| `coefficient_c1` | 17 | 16 | 17 | 65,025 |
| `coefficient_c2` | 17 | 16 | 17 | 43,596 |
| `coefficient_c3` | 17 | 15 | 17 | 19,499 |
| `horner_r1` | 17 | 16 | 17 | 43,596 |
| `horner_r2` | 17 | 16 | 17 | 65,025 |
| `mantissa_product` | 30 | 29 | 28 | 268,513,234 |

The coefficient/Horner words remain the same scaled integers, not a rescaled
format. The 29-bit mantissa candidate retains the same 28 fractional bits.
P017 reported the listed maxima during a historical exhaustive run of all
3,133,452 valid inputs. That full-domain analysis was not rerun as part of
INVSQRT-002; the present experiment checks the candidate words on its own
deterministic corpus.

## 5. Candidate evaluation and precision interpretation

For each input, the runner calls the unchanged baseline once and reads the
specified intermediate integers from its `FixedPointResult`. It masks each
integer to the proposed unsigned width and records overflow/underflow. If
any selected word fails to fit, that candidate's output is marked unavailable
and it cannot pass.

If all selected words fit, the candidate output numerator is the unchanged
baseline numerator. This is exact at the **storage representation** level;
it does not simulate altered-width arithmetic operations or prove that a
reversible implementation has the same carries, cleanup, or phase behavior.

The local contract specifies `precision_bits = 24` and describes tolerance as
`2^-24 beta/sqrt(x)` turns. With `beta = 1`, the experiment applies the
corresponding relative phase-error condition:

`abs(estimated_phase_turns - 1/sqrt(x)) / (1/sqrt(x)) <= 2^-24`

The threshold is exactly `1/2^24 = 5.9604644775390625e-8`. The estimated
phase is the fixed-point numerator divided by `2^40`; the target is obtained
from `reference_math.phase_turns_oracle` at 70 Decimal digits. This is the
repository-contract interpretation, **not** a fresh execution of the
competition verifier. The artifact records that the official verifier was
not run.

Underflow is counted only if a positive baseline word maps to zero without
overflow. No candidate changes the binary point or truncation precision, so
that condition is not expected for an exact fit check. A wrapped value that
exceeds the candidate width is counted as overflow, not underflow.

## 6. Input corpus and method

The corpus is deterministic and sorted by input. It contains **387 distinct
valid inputs**, assembled from:

- both valid-domain endpoints and their seven nearest neighbors;
- `reference_math.boundary_inputs()` normalization and polynomial edges;
- the C01 critical-boundary generator;
- 12 explicit P017-extrema/numerically difficult witnesses, including
  `4,094`, `16,382`, `49,063`, `1,048,575`, `2,588,411`, and `3,012,415`;
- 256 unique interior inputs sampled with Python's `random.Random` using seed
  `20261203`.

Reasons are attached per input and may overlap; their category counts are not
additive. The complete sorted corpus and per-input measurements are preserved
in the JSON artifact.

The experiment uses the independent Decimal phase oracle rather than the
baseline output as its accuracy reference. Candidate and baseline outputs
are separately passed through the same oracle error calculation. Since every
candidate word fits in this sample, the candidate values equal baseline
values exactly.

## 7. Results

All metrics below cover the 387-input corpus. `Maximum absolute error` is
measured in turns; relative errors and RMS metrics are dimensionless.

| Evaluation | Max absolute error (turns) | Input | Max relative error | Input | RMS absolute error (turns) | RMS relative error | Overflow | Underflow | Precision |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Baseline | `1.676380634307861328125e-8` | 1 | `2.8426147080139416141e-8` | 2,588,411 | `1.0349061430727633525e-9` | `6.7255036381707451601e-9` | 0 | 0 | PASS |
| C01 | `1.676380634307861328125e-8` | 1 | `2.8426147080139416141e-8` | 2,588,411 | `1.0349061430727633525e-9` | `6.7255036381707451601e-9` | 0 | 0 | PASS |
| C02 | `1.676380634307861328125e-8` | 1 | `2.8426147080139416141e-8` | 2,588,411 | `1.0349061430727633525e-9` | `6.7255036381707451601e-9` | 0 | 0 | PASS |
| C03 | `1.676380634307861328125e-8` | 1 | `2.8426147080139416141e-8` | 2,588,411 | `1.0349061430727633525e-9` | `6.7255036381707451601e-9` | 0 | 0 | PASS |

All three candidates passed the experiment's **corpus screening gates**:
every selected word fit, and the unchanged phase numerator met the
repository-interpreted 24-bit relative-error condition. Each has the same
maximum and RMS error as the baseline because no candidate arithmetic is
recomputed in this experiment. There were no failed inputs or skipped
corpus inputs.

### Evidence status

| Claim | Status | Qualification |
|---|---|---|
| Baseline results on this 387-input corpus | VERIFIED | Reproduced by this runner and compared with the Decimal oracle |
| Candidate words fit on this corpus | VERIFIED | Exact unsigned fit checks; zero overflows/underflows |
| Candidate phase outputs equal baseline on this corpus | VERIFIED | Conditional reuse after exact word-fit checks |
| Candidate arithmetic is correct under altered physical widths | UNVERIFIED | No independent altered-width pipeline was implemented |
| P017 extrema cover the full valid domain | PARTIALLY VERIFIED | Historical P017 report documents exhaustive model analysis; not rerun here |
| Candidate arithmetic is correct over the full domain | UNVERIFIED | This experiment's candidate checks are corpus-limited |
| Candidate maps to official circuit registers | BLOCKED | No authoritative circuit mapping or carry/wrap proof |
| Official verifier acceptance | BLOCKED | Verifier was not run |
| Quantum resource or competition-score improvement | NOT MEASURED | No circuit or resource backend was used |

## 8. Test and reproducibility results

### Tests

Exact command:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src pytest -q -p no:cacheprovider tests/test_precision_experiment.py tests/test_fixed_point.py tests/test_fixed_point_differential.py tests/test_c01_range_audit.py tests/test_register_width_analysis.py
```

Result: **254 passed, 0 failed, 0 skipped in 5.81 seconds**. This includes
candidate width fitting, forced overflow handling, precision-contract
interpretation, independent-oracle comparison, result-document integrity,
deterministic corpus generation, and all selected existing fixed-point,
differential, C01 range-audit, and P017 register-width tests.

The new source and test modules also passed Python AST parsing and a
trailing-whitespace check. `ruff` is not installed and there is no Ruff
configuration in `pyproject.toml`; no Ruff result is claimed. `git diff
--check` passed for tracked changes (there were no tracked diffs).

### Runtime and environment

- Python: CPython 3.14.4
- NumPy: 2.3.5
- pytest: 9.0.2
- Seed: `20261203`
- Seeded interior count: 256
- Total unique corpus count: 387
- Full-domain candidate run: no
- Reported generation runtime: approximately 0.81 seconds

Exact generation command:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m invsqrt_opt.precision_experiment --seed 20261203 --representative-count 256
```

The experiment was run again with the same seed and count, writing a temporary
copy outside the repository. `cmp` reported the JSON artifacts byte-identical.
The reproducibility command was:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m invsqrt_opt.precision_experiment --seed 20261203 --representative-count 256 --output /tmp/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS_REPRO.json
cmp results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json /tmp/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS_REPRO.json
```

The runner records runtime versions, seed, contract interpretation,
source-file SHA-256 digests, candidate definitions, input reasons, all
per-input values, and aggregate metrics in
[`INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json`](../../results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json).

## 9. Limitations and unresolved assumptions

1. **No independent candidate arithmetic.** Candidate outputs derive from
   baseline stage values after testing their fit. Any claim that a real
   altered-width arithmetic pipeline preserves all downstream operations
   remains unverified.
2. **Corpus rather than exhaustive candidate validation.** P017 reports
   exhaustive baseline extrema over the complete valid domain, but this
   experiment did not independently repeat those 3,133,452 evaluations for
   each candidate.
3. **Model-to-circuit gap.** P017 marks circuit mapping unresolved. A narrower
   scalar model word does not establish a narrower quantum register or safe
   reversible carry behavior.
4. **Verifier contract.** The 24-bit phase-tolerance comparison follows the
   repository contract description and `beta=1`; the official verifier and
   exact output-quantization path were not executed here.
5. **No change to the default.** The baseline still accepts only its
   source-defined default precision. These candidates are isolated screening
   configurations, not enabled runtime options.
6. **No performance or resource data.** The 0.81-second runtime is only the
   classical experiment's execution time. It is not a speedup, quantum
   resource measurement, or official score result.
7. **Range proof boundary.** P017's documented full-domain extrema are
   exhaustive observations of its classical model, not an analytical proof
   for inputs outside the benchmark domain or proof of circuit behavior.

## 10. Files created and preservation

Created for INVSQRT-002:

- `src/invsqrt_opt/precision_experiment.py` — deterministic corpus, isolated
  width candidates, fit evaluation, validation, and CLI runner.
- `tests/test_precision_experiment.py` — focused candidate and reproducibility
  tests.
- `results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json` — raw inputs, results,
  environment, and summary.
- `docs/research/INVSQRT_002_FIXED_POINT_REGISTER_WIDTH_EXPERIMENT.md` — this
  report.

No existing source, test, report, DQI artifact, cache, or user change was
modified. No files were staged, committed, or pushed. The default fixed-point
implementation, reference mathematics, verifier behavior, and dependencies
were not changed.

## 11. Recommended next experiment

Before any integration proposal, implement a separately named candidate model
that performs the full fixed-point operations with the proposed word widths
and the same documented binary-point and truncation rules. Compare every
candidate stage and final phase numerator against the unchanged baseline for
all `3,133,452` valid inputs, recording first mismatch, maxima, and error
statistics. Keep the candidate opt-in and isolated.

Only after scalar full-domain equivalence is established should the team
owners assess canonical register mapping, reversible carry/wrap behavior,
scratch restoration, circuit construction, and official-verifier acceptance.
Those are separate ownership and evidence gates; this experiment does not
approve them.
