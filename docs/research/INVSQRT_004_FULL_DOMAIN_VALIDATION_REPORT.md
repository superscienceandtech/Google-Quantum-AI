# INVSQRT-004 — Full-Domain Validation of Reduced-Width Candidates

## 1. Executive summary

**Disposition: all three INVSQRT-003 candidates pass exhaustive
computational testing over the complete documented integer input domain.**

The valid domain is the inclusive range `1..3,133,452` (3,133,452 inputs).
For every input, this experiment ran the unchanged baseline and each genuine
reduced-width candidate, compared all recorded pipeline stages and final
phase numerator, and measured the candidate phase against the independent
70-digit Decimal oracle.

| Candidate | Inputs | Arithmetic failures | Overflow / underflow | Stage mismatches | Output mismatches | Precision violations | Decision |
|---|---:|---:|---:|---:|---:|---:|---|
| C01 — `C01_COEFFICIENT_WORDS` | 3,133,452 | 0 | 0 / 0 | 0 | 0 | 0 | PASS |
| C02 — `C02_COEFFICIENTS_AND_HORNER` | 3,133,452 | 0 | 0 / 0 | 0 | 0 | 0 | PASS |
| C03 — `C03_COEFFICIENTS_HORNER_PRODUCT` | 3,133,452 | 0 | 0 / 0 | 0 | 0 | 0 | PASS |

Each candidate's maximum relative phase error was
`2.842614708013941614117521216687986806611850406336682228951484899913194e-8`,
below the documented `2^-24 = 5.9604644775390625e-8` limit. Each candidate
had zero numerator difference from the baseline for all inputs.

This is **exhaustive computational testing of the finite domain**, not a
formal mathematical proof. It establishes empirical equality for every
listed integer input under the implemented classical models. It does not
establish quantum circuit equivalence, official verifier acceptance, or
resource/score improvement.

## 2. Repository preflight and preservation

| Item | Observed before implementation |
|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` |
| Branch | `feat/invsqrt-optimization` |
| HEAD | `44f81ae566c71b5353ef98dcd0a0a31dd4613d55` |
| Upstream | `origin/feat/invsqrt-optimization` |
| Ahead / behind | 0 / 0 |
| Staged changes | None |
| Tracked modifications | None |

The pre-existing untracked DQI bytecode/cache paths, INVSQRT-001 audit report,
INVSQRT-002/003 reports and artifacts, and INVSQRT-002/003 implementation and
tests were preserved. The INVSQRT-003 result artifact's seven recorded source
hashes matched the current baseline, oracle, P017/C01, and candidate source
files before this work. The baseline and candidate implementation files were
not modified during INVSQRT-004.

No files were staged, committed, pushed, cleaned, or deleted.

## 3. Exact domain and output contract

`OFFICIAL_INVSQRT_SPEC` in
[`contract.py`](../../src/invsqrt_opt/contract.py) defines:

- `minimum_input = 1`;
- `maximum_input = 3,133,452`;
- `input_width = 22`;
- `beta = 1`;
- `precision_bits = 24`.

The contract's `validate_input` accepts integer inputs in this inclusive
range; it rejects booleans, non-integers, values below 1, and values above
3,133,452. Thus zero is **not valid**. Existing contract tests confirm both
endpoints and reject out-of-range values. The P017 report documents its full
baseline input sweep over the same inclusive range.

Inputs are ordinary integers, not fixed-point encoded values. The modeled
output is a phase numerator over `2^40`, compared with the target phase
`beta/sqrt(x)` turns. This experiment uses the repository's stated relative
phase criterion:

`abs(estimated_phase_turns - beta/sqrt(x)) / (beta/sqrt(x)) <= 2^-24`

with `beta=1`. The Decimal target comes from
[`phase_turns_oracle`](../../src/invsqrt_opt/reference_math.py), evaluated at
70 decimal digits. The official verifier was not executed.

## 4. Validation classification and method

This result is classified as **EXHAUSTIVE_COMPUTATIONAL_TESTING**:

1. Enumerate every integer from 1 through 3,133,452, inclusive, in ascending
   order; no random sample or boundary-only substitution is used.
2. Execute the unchanged `fixed_point_reference` baseline.
3. Execute C01, C02, and C03 through the separate
   [`evaluate_reduced_width`](../../src/invsqrt_opt/reduced_width_arithmetic.py)
   pipeline, with each candidate width enforced at its actual coefficient
   load, Horner output/operand, or product row accumulation.
4. Compare the candidate and baseline's normalization, interval, coefficient
   values, delta terms, Horner values, square, product, correction, and final
   result.
5. Compare each candidate phase independently against the Decimal oracle and
   count precision violations.
6. Track failures, overflows, underflows, output mismatches, and per-narrowed
   stage minima/maxima with witness inputs.

Candidate results are not populated from baseline intermediate values. The
baseline is evaluated separately and is used only for differential
comparison. Any candidate arithmetic failure is retained in the result and
prevents that candidate from passing.

### Evidence terminology

- **Exhaustive computational testing:** every element of the finite
  contract-defined domain was run through the tested implementation.
- **Sampled empirical validation:** only a strict subset of the domain was
  run. INVSQRT-003 used this category for its 387-input corpus; INVSQRT-004
  did not.
- **Formal mathematical proof:** a deductive proof independent of executing
  all inputs. This work does not provide one.
- **Exhaustive proof over a finite domain:** ambiguous phrasing avoided here.
  Running all finite inputs is exhaustive *testing*, not a formal proof.

## 5. Candidate configurations and width boundaries

The widths exactly match the INVSQRT-002 JSON and INVSQRT-003 candidate
definitions. Coefficient/Horner scales remain `integer / 2^17`; the product
scale remains `integer / 2^28`.

| Stage | Candidate width | Representable range | Observed minimum (input) | Observed maximum (input) | At max representable value? |
|---|---:|---:|---:|---:|---|
| C01/02/03 `coefficient_c1` | 16 | 0–65,535 | 12,575 (3) | 65,025 (1) | No |
| C01/02/03 `coefficient_c2` | 16 | 0–65,535 | 2,956 (3) | 43,596 (1) | No |
| C01/02/03 `coefficient_c3` | 15 | 0–32,767 | 518 (3) | 19,499 (1) | No |
| C02/03 `horner_r1` | 16 | 0–65,535 | 2,441 (4,094) | 43,596 (1) | No |
| C02/03 `horner_r2` | 16 | 0–65,535 | 10,139 (16,382) | 65,025 (1) | No |
| C03 `mantissa_product` | 29 | 0–536,870,911 | 268,399,587 (49,063) | 268,513,234 (3,012,415) | No |

These are observed scalar integer ranges, not circuit register declarations.
P017's historical full-domain extrema witnesses are included in this full
domain sweep; the observed extrema above agree with the P017 report.

The exact unsigned capacity boundary and the first value beyond capacity were
also tested independently for widths 1, 15, 16, and 29. Each exact maximum
`2^width - 1` was accepted; `2^width` raised an explicit overflow.
Negative values were rejected as unsigned underflow. Product accumulation
tests confirm that overflow is detected at the row where the accumulator
first exceeds its width. Row truncation tests verify the source's right-shift
discard behavior rather than rounding.

No observed candidate value attained the width maximum; there were no values
above the maximum during valid-domain execution. Consequently, the exact
boundary checks are isolated helper tests, not claims that an input in the
valid domain produces a width-edge value.

## 6. Full-domain results

### 6.1 Phase accuracy

| Model | Maximum absolute error (turns) / input | Maximum relative error / input | RMS absolute error (turns) | RMS relative error | Violations |
|---|---|---|---:|---:|---:|
| Baseline | `1.676380634307861328125e-8` / 1 | `2.8426147080139416e-8` / 2,588,411 | `1.4974914017288599e-11` | `5.8774978784039064e-9` | 0 |
| C01 | `1.676380634307861328125e-8` / 1 | `2.8426147080139416e-8` / 2,588,411 | `1.4974914017288599e-11` | `5.8774978784039064e-9` | 0 |
| C02 | `1.676380634307861328125e-8` / 1 | `2.8426147080139416e-8` / 2,588,411 | `1.4974914017288599e-11` | `5.8774978784039064e-9` | 0 |
| C03 | `1.676380634307861328125e-8` / 1 | `2.8426147080139416e-8` / 2,588,411 | `1.4974914017288599e-11` | `5.8774978784039064e-9` | 0 |

The more precise values and witnesses are in the JSON artifact. All candidate
phase outputs were compared against the independent oracle; equality with
baseline does not substitute for the oracle comparison.

### 6.2 Arithmetic and differential correctness

| Candidate | Inputs executed | Stage mismatches | Inputs with any stage mismatch | Output mismatches | Max numerator difference | Arithmetic failures | Overflow | Underflow |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C01 | 3,133,452 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| C02 | 3,133,452 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| C03 | 3,133,452 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

Each candidate's final output numerator and every listed intermediate stage
matched the baseline for every valid input. The output numerator difference
was zero across the domain, so there is no worst differing-input witness.

### 6.3 Candidate decisions

- **C01 — PASS for full-domain scalar arithmetic and precision.** All
  3,133,452 inputs were evaluated; zero failures, width events, stage/output
  mismatches, or precision violations.
- **C02 — PASS for full-domain scalar arithmetic and precision.** Same
  complete-domain evidence, including both narrowed Horner words.
- **C03 — PASS for full-domain scalar arithmetic and precision.** Same
  complete-domain evidence, including row-by-row 29-bit product accumulation.

These pass decisions are specific to the implemented classical integer
pipeline and contract domain.

## 7. Runtime and reproducibility

Environment: CPython 3.14.4, NumPy 2.3.5, pytest 9.0.2, Linux runtime.
The NumPy package is recorded for environment provenance; the arithmetic
experiment itself uses Python integers and Decimal.

First exhaustive run:

- Command:
  `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src time -p python -B -m invsqrt_opt.full_domain_validation`
- Overall wall-clock runtime: **1,034.57 seconds** (17 minutes, 14.57 seconds).
- Baseline arithmetic time: **172.58 seconds**, about **18,156 inputs/s**.
- C01 candidate arithmetic time: **217.92 seconds**, about **14,379 inputs/s**.
- C02 candidate arithmetic time: **217.23 seconds**, about **14,424 inputs/s**.
- C03 candidate arithmetic time: **217.22 seconds**, about **14,425 inputs/s**.

The overall runtime includes independent oracle work, stage comparisons,
aggregation, and finalization; candidate-specific timing covers the measured
candidate arithmetic calls. These are diagnostic classical timings only.

The full validation was repeated with the same code and domain, writing a
temporary JSON file. Deterministic content is compared after removing only
runtime fields (`wall_clock_elapsed_seconds`, `runtime_seconds`, and
`inputs_per_second`), since those naturally vary between executions. All
domain, source hashes, candidate configurations, extrema, error metrics,
counts, and decisions matched exactly. The repeat runtime was **972.30
seconds**.

Exact repeat command:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src time -p python -B -m invsqrt_opt.full_domain_validation --output /tmp/INVSQRT_004_FULL_DOMAIN_VALIDATION_REPRO.json
```

The results include the command, complete inclusive range, coverage
classification, runtime diagnostics, source SHA-256 values, and all
candidate aggregate evidence. No random seed is used because enumeration is
deterministic and exhaustive.

## 8. Test results

Initial focused suite command:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src pytest -q -p no:cacheprovider tests/test_full_domain_validation.py tests/test_reduced_width_arithmetic.py tests/test_reduced_width_experiment.py tests/test_precision_experiment.py tests/test_fixed_point.py tests/test_fixed_point_differential.py tests/test_c01_range_audit.py tests/test_register_width_analysis.py
```

Result: **316 passed, 0 failed, 0 skipped in 10.24 seconds**.

The final expanded relevant suite also includes the domain-contract and
independent-reference tests:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src pytest -q -p no:cacheprovider tests/test_full_domain_validation.py tests/test_reduced_width_arithmetic.py tests/test_reduced_width_experiment.py tests/test_precision_experiment.py tests/test_contract.py tests/test_reference_math.py tests/test_fixed_point.py tests/test_fixed_point_differential.py tests/test_c01_range_audit.py tests/test_register_width_analysis.py
```

Result: **371 passed, 0 failed, 0 skipped in 8.75 seconds**.

The tests cover the inclusive domain and zero rejection, exhaustive
classification and partial-range rejection, candidate width execution,
observed extrema aggregation, exact width limits and one-beyond behavior,
row-accumulator overflow, truncation transitions, independent oracle
comparison, deterministic-content normalization, and the relevant
INVSQRT-001/002/003 baseline and candidate tests.

The test suite's finite unit assertions are not the full-domain evidence by
themselves; that evidence comes from the two recorded execution runs.

## 9. Proof status and limitations

- **Exhaustive computational testing:** VERIFIED for all 3,133,452 valid
  integer inputs in the classical baseline and candidate implementations.
- **Sampled empirical validation:** NOT the INVSQRT-004 method; INVSQRT-003
  remains the prior sampled experiment.
- **Formal mathematical proof:** NOT PROVIDED. Executing every input does not
  constitute a deductive proof of the implementation or generalize outside
  the documented domain.
- **Quantum circuit equivalence:** NOT ESTABLISHED. No official circuit,
  reversible carry mapping, scratch-restoration proof, or quantum backend was
  used.
- **Official verifier acceptance:** NOT TESTED. The phase threshold is applied
  according to the repository contract wording and Decimal oracle.
- **Resource or score improvement:** NOT MEASURED OR CLAIMED. Selected scalar
  widths are not qubit counts or circuit savings.

The P017 range measurements were historical full-domain observations of the
baseline scalar model. INVSQRT-004 independently reruns the candidate path and
baseline over the whole contract domain and confirms their exact equality
under the code's modeled arithmetic semantics; it does not prove that the
semantics match an authenticated official circuit.

## 10. Files created and integrity

Created for INVSQRT-004:

- `src/invsqrt_opt/full_domain_validation.py`
- `tests/test_full_domain_validation.py`
- `results/INVSQRT_004_FULL_DOMAIN_VALIDATION_RESULTS.json`
- `docs/research/INVSQRT_004_FULL_DOMAIN_VALIDATION_REPORT.md`

The baseline, INVSQRT-002/003 artifacts, DQI files, caches, and all pre-existing
untracked work were preserved. No dependencies were added.

Recommended next step: submit these classical full-domain results to the
appropriate mathematical, verification, and architecture owners for
independent review. Any circuit-level width change still requires canonical
register mapping, reversible arithmetic/carry semantics, scratch cleanup,
and official verification/resource measurement under the respective owners.
