# INVSQRT-003 — Genuine Reduced-Width Arithmetic and Precision Validation

## 1. Executive summary

**Result: all three INVSQRT-002 candidates passed the genuine scalar
reduced-width arithmetic experiment on the unchanged 387-input deterministic
corpus.**

INVSQRT-003 implements and executes the full classical fixed-point pipeline
separately from the baseline. It enforces each candidate width when a selected
coefficient is loaded, when narrowed Horner outputs are produced and reused,
and during each row accumulation of the narrowed mantissa-product register.
The reduced-width implementation does not call the baseline to produce
candidate arithmetic or candidate outputs. The unchanged baseline is run
independently for comparison, and both are assessed against the independent
70-digit Decimal phase oracle.

For all candidates and all 387 inputs:

- candidate arithmetic failures: **0**;
- overflow / underflow events: **0 / 0**;
- intermediate-stage mismatches against baseline: **0**;
- output numerator differences from baseline: **0**;
- maximum relative phase error: **2.8426147080139416141e-8**, below
  `2^-24 = 5.9604644775390625e-8`;
- RMS absolute phase error: **1.0349061430727633525e-9 turns**;
- RMS relative phase error: **6.7255036381707451601e-9**.

The evidence supports exact arithmetic equivalence on this corpus for the
selected classical integer widths. It is not a full-domain exhaustive proof,
an analytical proof of extrema, a quantum-circuit equivalence result, an
official verifier run, or evidence of qubit/resource/score savings.

## 2. Baseline arithmetic semantics

The unchanged source of truth is
[`fixed_point.py`](../../src/invsqrt_opt/fixed_point.py). INVSQRT-003
reproduces its operation order and integer behavior in an isolated module.
No baseline code or default configuration was changed.

### 2.1 Representations and widths

All modeled baseline intermediate register values on the valid input domain
are nonnegative integers. No signed fixed-point register is defined for the
candidate words.

| Value | Baseline register width | Fractional bits | Representation / qualification |
|---|---:|---:|---|
| Input `x` | 22 | 0 | Unsigned integer in `[1, 3,133,452]` |
| Normalized input | 22 | 0 | `x << (2 * shift_pairs)` |
| Coefficients `c0..c3` | 17 each | 17 | Unsigned coefficient integers scaled by `2^17` |
| Horner `r1..r3` | 17 each | 17 | Unsigned accumulator integers scaled by `2^17` |
| Square | 28 | 28 | Unsigned integer scaled by `2^28` |
| Mantissa product | 30 | 28 | Unsigned integer scaled by `2^28` |
| Newton correction | No explicit declared register width | 28 by P017 inventory | Python integer `(3 << 28) - product`; no separate width assertion at assignment |
| Newton result before denormalization | 30 | 29 | Product helper limit is `result_bits + 1 = 30` |
| Phase numerator | 40 | 40 | Unsigned numerator over denominator `2^40` |

For unsigned fixed-point values, total register width includes all stored bits;
fractional width describes scaling, not an additional field. The implied
integer-bit counts are therefore 0 for coefficient/Horner words, 0 for the
square, 2 for the mantissa product, 1 for the Newton result, and 0 for the
phase numerator. These are representation descriptions of the Python model,
not official circuit register declarations. The code does not declare a
separate storage width for the `delta_terms` list or `correction_register`;
no additional width is inferred for either.

The default `FixedPointPrecision` parameters are:

| Parameter | Value |
|---|---:|
| `delta_bits` | 14 |
| `coef_bits` | 17 |
| `square_bits` | 28 |
| `product_bits` | 28 |
| `result_bits` | 29 |
| Phase output bits (`result_bits + n_p + 1`, `n_p=10`) | 40 |

### 2.2 Coefficient conversion, truncation, and rounding

The coefficient table is produced by the unchanged source using binary64
coefficient operations followed by Python `round`, i.e. nearest integer with
ties-to-even. The exact four coefficient rows tested by the repository are:

| Case | `(c0, c1, c2, c3)` |
|---:|---|
| 0 | `(131064, 65025, 43596, 19499)` |
| 1 | `(107018, 35568, 16720, 5866)` |
| 2 | `(92676, 22990, 7707, 1724)` |
| 3 | `(75673, 12575, 2956, 518)` |

For `_truncated_product`, each row's exponent is
`output_fraction_bits - operand_fraction_bits + weight`. The row contribution
is a left shift for a nonnegative exponent and a right shift otherwise.
Right shifts discard low bits; no rounding compensation is applied. These
per-row truncated contributions are summed as Python integers.

### 2.3 Pipeline order and range behavior

1. Normalize the 22-bit input with `shift_pairs = (22 - bit_length(x)) // 2`
and left-shift by `2 * shift_pairs`.
2. Select one of four coefficient rows from the normalized high bits.
3. Build the delta control/weight terms from normalized bits.
4. Evaluate three Horner subtractions in order. Each delta product uses
   17 fractional output bits, 17 fractional operand bits, and a 17-bit
   product limit. Each result must be strictly positive and less than `2^17`.
5. Build the square bit by bit, retaining terms up to 28 fractional
   positions; reject a result at or above `2^28`.
6. Multiply the normalized input by the square using row-wise truncation:
   output fractional width 28, operand fractional width 28, and a
   30-bit (`product_bits + 2`) accumulator limit.
7. Form `correction = (3 << 28) - product` using integer subtraction.
8. Multiply the selected Horner bits by the correction using row-wise
   truncation, with 29 fractional output bits, 28 fractional operand bits,
   and a 30-bit (`result_bits + 1`) accumulator limit.
9. Left-shift the result by `shift_pairs` and reject output values at or above
   `2^40`.

The baseline does not use modular wraparound for these modeled intermediates.
It raises on an out-of-range product, square, Horner value, or final phase
output. Horner's `current <= 0` guard includes zero; a zero Horner value is a
baseline arithmetic failure, not a valid zero encoding. There is no separate
general underflow counter in the baseline. INVSQRT-003 reports a negative
unsigned subtraction as underflow and preserves the baseline's stricter
positive-Horner guard as an arithmetic failure.

## 3. Exact candidate configurations

INVSQRT-003 loads the exact candidate definitions and corpus from
[`INVSQRT-002_FIXED_POINT_WIDTH_RESULTS.json`](../../results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json),
then verifies the stored corpus and candidate configurations against the
reconstructed INVSQRT-002 definitions before running.

| Candidate | Narrowed values | Baseline bits | Candidate bits | Selected-word reduction |
|---|---|---:|---:|---:|
| C01 — `C01_COEFFICIENT_WORDS` | `coefficient_c1`: 17→16; `coefficient_c2`: 17→16; `coefficient_c3`: 17→15 | 51 | 47 | 4 |
| C02 — `C02_COEFFICIENTS_AND_HORNER` | C01 plus `horner_r1`: 17→16 and `horner_r2`: 17→16 | 85 | 79 | 6 |
| C03 — `C03_COEFFICIENTS_HORNER_PRODUCT` | C02 plus `mantissa_product`: 30→29 | 115 | 108 | 7 |

All coefficient and Horner scales remain `integer / 2^17`; the product scale
remains `integer / 2^28`. These sums are only selected scalar-word widths, not
circuit qubits or resource counts.

## 4. Genuine reduced-width implementation

[`reduced_width_arithmetic.py`](../../src/invsqrt_opt/reduced_width_arithmetic.py)
implements a separate full pipeline:

- It regenerates the source coefficient row and stores selected `c1`, `c2`,
  and `c3` values with their candidate widths before using them.
- Horner products consume the values currently held in the candidate-sized
  words. `r1` and `r2` are range-checked and stored at their candidate widths
  before becoming operands in later operations.
- C03 accumulates each mantissa-product row directly under the 29-bit limit;
  it does not calculate the baseline 30-bit product and then repack it.
- The square, correction, final product, and phase stages independently run
  with the unchanged source semantics and their source-defined widths.
- Width violations raise `ArithmeticFailure`; there is no mask-and-continue
  behavior and no candidate width is silently increased.
- The runner separately computes the unchanged baseline and checks every
  recorded pipeline intermediate, including normalization, interval selection,
  coefficient table row, delta terms, Horner results, square, product,
  correction, and final result.

`store_unsigned`, `unsigned_subtract`, and `truncated_product` provide
explicit boundary checks. Negative unsigned values are reported as
underflow; values at or above `2^width` are overflow. The source contract
defines these candidate intermediates as unsigned, so no signed register
encoding is invented. The test suite verifies negative subtraction is caught
before an unsigned store.

## 5. Corpus and experimental controls

The runner reconstructs and byte-for-byte compares the corpus against
INVSQRT-002 before using it. It consists of **387 unique valid inputs**:

- domain endpoints and their immediate neighbors;
- normalization and polynomial boundary values from
  `reference_math.boundary_inputs()`;
- all inputs emitted by the P016/C01 critical-boundary generator used in
  INVSQRT-002;
- P017 extrema witnesses and numerically difficult cases, including
  `4,094`, `16,382`, `49,063`, `1,048,575`, `2,588,411`, and `3,012,415`;
- 256 seeded interior values using Python `random.Random` seed `20261203`.

Input categories overlap. The corpus is not the full valid domain. The full
INVSQRT-002 raw corpus and per-input stage traces are included in the new
results artifact.

Controls and independence:

- The baseline runs through unchanged `fixed_point_reference`.
- Candidate outputs come only from the isolated reduced-width pipeline.
- Both output phases are compared with `reference_math.phase_turns_oracle`
  at 70 Decimal digits; the oracle is independent of baseline and candidates.
- The result records per-input candidate values, failures, stage comparison,
  numerator difference, and oracle phase.
- The candidate runner checks pinned INVSQRT-002 hashes for the baseline,
  oracle, P017, C01, and INVSQRT-002 experiment sources before running.
- JSON has no wall-clock timestamp and is reproducible with the recorded
  seed, environment, corpus, and source hashes.

### Precision contract

The repository contract sets `precision_bits=24` and states tolerance as
`2^-24 beta/sqrt(x)` turns. INVSQRT-003 uses the equivalent relative phase
criterion with `beta=1`:

`abs(estimated_phase_turns - 1/sqrt(x)) / (1/sqrt(x)) <= 2^-24`

The exact bound is `5.9604644775390625e-8`. The estimated phase is the
candidate numerator divided by `2^40`; the independent target is
`phase_turns_oracle(x)`. This is the repository's stated interpretation, not
a new reading of or execution against the official verifier. The artifact
records `official_verifier_executed: false`.

## 6. Precision and differential results

Results are over 387 inputs. Error values are Decimal measurements; absolute
phase errors are in turns.

| Candidate | Max absolute error (turns) / input | Max relative error / input | RMS absolute error (turns) | RMS relative error | Overflow | Underflow | Arithmetic failures | Stage mismatches | Max numerator diff | Precision |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| Baseline | `1.676380634307861328125e-8` / 1 | `2.8426147080139416141e-8` / 2,588,411 | `1.0349061430727633525e-9` | `6.7255036381707451601e-9` | 0 | 0 | — | — | — | PASS |
| C01 | `1.676380634307861328125e-8` / 1 | `2.8426147080139416141e-8` / 2,588,411 | `1.0349061430727633525e-9` | `6.7255036381707451601e-9` | 0 | 0 | 0 | 0 | 0 | PASS |
| C02 | `1.676380634307861328125e-8` / 1 | `2.8426147080139416141e-8` / 2,588,411 | `1.0349061430727633525e-9` | `6.7255036381707451601e-9` | 0 | 0 | 0 | 0 | 0 | PASS |
| C03 | `1.676380634307861328125e-8` / 1 | `2.8426147080139416141e-8` / 2,588,411 | `1.0349061430727633525e-9` | `6.7255036381707451601e-9` | 0 | 0 | 0 | 0 | 0 | PASS |

All 387 candidate executions completed for each candidate. There were no
failed inputs. For every candidate and every corpus input, all recorded
intermediate values equaled the baseline and the phase numerator difference
was exactly zero. RMS phase difference from baseline is zero for all three.
When no output differences exist, the results record no “worst difference”
input because there is no differing input.

### Disposition by evidence scope

| Claim | Status |
|---|---|
| Genuine reduced-width scalar arithmetic executed on the 387-input corpus | VERIFIED |
| Exact candidate stage equality with baseline on the 387-input corpus | VERIFIED |
| 24-bit relative phase criterion met on the 387-input corpus | VERIFIED |
| Selected reduced words fit on the 387-input corpus | VERIFIED |
| Candidate arithmetic behavior across the entire 3,133,452-input domain | UNVERIFIED by INVSQRT-003 |
| General analytical bounds outside P017's observed domain | UNVERIFIED |
| Official circuit register mapping, reversible carry behavior, or cleanup | BLOCKED |
| Official verifier acceptance | BLOCKED / NOT RUN |
| Qubit, gate, quantum-resource, or official score improvement | NOT MEASURED |

## 7. Overflow, underflow, and failure analysis

No candidate encountered an arithmetic failure, overflow, or underflow in the
corpus. Negative subtraction and exact candidate-width overflow were tested
with deliberately invalid test values/configurations:

- `store_unsigned(-1, 3)` reports underflow;
- `store_unsigned(8, 3)` reports overflow;
- an undersized candidate product register fails at the row where its
  accumulator first exceeds the configured width;
- a zero Horner result fails the baseline's strictly-positive Horner guard.

These are test-only failure-path checks; no such failure was suppressed from
the experiment. The results schema retains a failure kind, stage, message,
and input if a future valid-corpus run fails. Precision summaries include
only outputs actually produced, and any arithmetic failure prevents the
candidate from passing.

## 8. Tests, environment, and reproduction

### Final relevant test run

Command:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src pytest -q -p no:cacheprovider tests/test_reduced_width_arithmetic.py tests/test_reduced_width_experiment.py tests/test_precision_experiment.py tests/test_fixed_point.py tests/test_fixed_point_differential.py tests/test_c01_range_audit.py tests/test_register_width_analysis.py
```

Result: **301 passed, 0 failed, 0 skipped in 17.51 seconds**.

Coverage includes genuine candidate stages, unsigned boundaries,
underflow/overflow handling, row-wise truncation, fixed-point coefficient
values/rounding preservation, candidate multiplication width, full-corpus
stage differential comparison, independent-oracle precision, result
validation, deterministic regeneration, and the relevant existing baseline,
differential, P016/C01, P017, and INVSQRT-002 suites.

All four new Python files passed AST parsing. No external dependencies were
added. Ruff is not installed/configured in this repository; no Ruff result is
claimed.

### Runtime and commands

- Python: CPython 3.14.4
- NumPy: 2.3.5
- pytest: 9.0.2
- Seed: `20261203`
- Seeded interior count: 256
- Total corpus: 387 inputs
- Experiment generation runtime: approximately 4.24 seconds

Exact command:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m invsqrt_opt.reduced_width_experiment --seed 20261203 --representative-count 256
```

The experiment was repeated with the same seed and count, writing a second
JSON file outside the repository; `cmp` confirmed the two files are
byte-identical. The results artifact
[`INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_RESULTS.json`](../../results/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_RESULTS.json)
contains exact commands, software versions, source hashes, all inputs, all
candidate traces and failures, and aggregate measurements.

## 9. Limitations and next experiment

1. The candidate runs cover the INVSQRT-002 387-input corpus, not every valid
   input. Although P017 documents exhaustive baseline range measurements
   over 3,133,452 inputs, that is not an exhaustive reduced-width run.
2. Exact stage equality on this corpus does not prove equivalence for all
   valid inputs or for any circuit realization.
3. The 24-bit condition follows the repository contract wording. The official
   verifier was not executed, and the contract's mirror/provenance caveats
   remain.
4. No canonical circuit register map, reversible carry/wrap implementation,
   scratch restoration proof, or quantum backend is available in this task.
5. Candidate widths describe selected scalar storage words only. No
   circuit-width, qubit, gate, resource, or official score claim is made.
6. The candidate model preserves the baseline's explicit row-truncation
   behavior. It does not evaluate alternate rounding rules or altered
   fractional precision.

**Recommended next experiment:** run the isolated candidate arithmetic over
the full valid domain `1..3,133,452`, recording per-stage overflow,
underflow, mismatch, and phase-error evidence for each candidate. That would
upgrade the current corpus result to exhaustive finite-domain evidence for
this classical model, but still would not constitute an analytical proof or
circuit/verifier approval.

## 10. Files created and preservation

Created for INVSQRT-003:

- `src/invsqrt_opt/reduced_width_arithmetic.py`
- `src/invsqrt_opt/reduced_width_experiment.py`
- `tests/test_reduced_width_arithmetic.py`
- `tests/test_reduced_width_experiment.py`
- `results/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_RESULTS.json`
- `docs/research/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_REPORT.md`

The baseline implementation, defaults, INVSQRT-002 artifacts, verifier,
reference mathematics, scoring logic, DQI files, caches, and existing
untracked work were preserved. No files were staged, committed, or pushed.
