# INVSQRT-006 — Candidate Width Search

## Executive summary

**C04 was not found.** A fresh ascending pass evaluated the baseline
over all `3,133,452` valid inputs and measured every P017 scalar
intermediate. Each already declared allocation is at its minimum
unsigned width for the exhaustive observed maximum, except the
reductions already captured by C01/C02/C03. No further width-only
candidate improves C03 without changing fixed-point precision.

This is exhaustive computational range evidence for the classical
model, not a formal proof or a quantum-circuit/resource result.

## Preflight and provenance

- Branch: `feat/invsqrt-optimization`; HEAD: `44f81ae566c71b5353ef98dcd0a0a31dd4613d55`.
- Repository: `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI`.
- All INVSQRT-005 deliverable hashes, its source hashes, and preserved
  INVSQRT-001 through INVSQRT-004 evidence hashes were verified before
  this search. Their hashes are recorded in the JSON.
- No staged or tracked modifications existed at preflight; DQI
  files, caches, earlier reports, and artifacts were preserved.

## Arithmetic-stage reconstruction

The source pipeline normalizes the integer input, selects one of four
coefficient rows, forms delta terms, performs three row-truncated
Horner subtractions, constructs the square bitwise, accumulates the
mantissa product row-by-row, subtracts from `3 << 28`, performs the
Newton-result row products, then denormalizes into the 40-bit phase
numerator. Coefficients and Horner values retain scale `2^17`; square
and product retain scale `2^28`; result and phase retain scales `2^29`
and `2^40`. Right shifts truncate; no rounding is introduced.

The C03 selected budget is:

| Register | Baseline width | C03 width | C03 savings | Observed maximum (input) | C03 representable range |
|---|---:|---:|---:|---:|---|
| coefficient_c1 | 17 | 16 | 1 | 65025 (1) | 0..65535 |
| coefficient_c2 | 17 | 16 | 1 | 43596 (1) | 0..65535 |
| coefficient_c3 | 17 | 15 | 2 | 19499 (1) | 0..32767 |
| horner_r1 | 17 | 16 | 1 | 43596 (1) | 0..65535 |
| horner_r2 | 17 | 16 | 1 | 65025 (1) | 0..65535 |
| mantissa_product | 30 | 29 | 1 | 268513234 (3012415) | 0..536870911 |

C03 sums `115 → 108` selected bits, saving 7 bits (`6.087%`).
The exhaustive maxima establish minimum width needs in the tested
domain. This search found **0 additional bits** below C03.

## Exhaustive stage ranges and search decisions

| Intermediate | Observed min (input) | Observed max (input) | Baseline allocated width | Minimum unsigned width | Effective C03 width | Unused capacity at C03 width | Search decision |
|---|---:|---:|---:|---:|---:|---:|---|
| input | 1 (1) | 3133452 (3133452) | 22 | 22 | 22 | 1060851 | NO_REDUCTION_WITHOUT_CHANGING_FIXED_POINT_WIDTH |
| shift_pairs | 0 (1048576) | 10 (1) | not explicitly allocated | 4 | not applicable | not applicable | NO_COMPARABLE_DECLARED_WIDTH |
| normalized | 1048576 (1) | 4194300 (1048575) | 22 | 22 | 22 | 3 | NO_REDUCTION_WITHOUT_CHANGING_FIXED_POINT_WIDTH |
| interval_case | 0 (1) | 3 (3) | not explicitly allocated | 2 | not applicable | not applicable | NO_COMPARABLE_DECLARED_WIDTH |
| coefficient_c0 | 75673 (3) | 131064 (1) | 17 | 17 | 17 | 7 | NO_REDUCTION_WITHOUT_CHANGING_FIXED_POINT_WIDTH |
| coefficient_c1 | 12575 (3) | 65025 (1) | 17 | 16 | 16 | 510 | C03_ALREADY_AT_MINIMUM_OBSERVED_WIDTH |
| coefficient_c2 | 2956 (3) | 43596 (1) | 17 | 16 | 16 | 21939 | C03_ALREADY_AT_MINIMUM_OBSERVED_WIDTH |
| coefficient_c3 | 518 (3) | 19499 (1) | 17 | 15 | 15 | 13268 | C03_ALREADY_AT_MINIMUM_OBSERVED_WIDTH |
| horner_r1 | 2441 (4094) | 43596 (1) | 17 | 16 | 16 | 21939 | C03_ALREADY_AT_MINIMUM_OBSERVED_WIDTH |
| horner_r2 | 10139 (16382) | 65025 (1) | 17 | 16 | 16 | 510 | C03_ALREADY_AT_MINIMUM_OBSERVED_WIDTH |
| horner_r3 | 65543 (65534) | 131064 (1) | 17 | 17 | 17 | 7 | NO_REDUCTION_WITHOUT_CHANGING_FIXED_POINT_WIDTH |
| square | 67123200 (65534) | 268402689 (1) | 28 | 28 | 28 | 32766 | NO_REDUCTION_WITHOUT_CHANGING_FIXED_POINT_WIDTH |
| mantissa_product | 268399587 (49063) | 268513234 (3012415) | 30 | 29 | 29 | 268357677 | C03_ALREADY_AT_MINIMUM_OBSERVED_WIDTH |
| newton_correction | 536793134 (3012415) | 536906781 (49063) | not explicitly allocated | 30 | not applicable | not applicable | NO_COMPARABLE_DECLARED_WIDTH |
| newton_result_before_denormalization | 536871164 (1048575) | 1073741806 (1) | 30 | 30 | 30 | 17 | NO_REDUCTION_WITHOUT_CHANGING_FIXED_POINT_WIDTH |
| phase_numerator | 621138295 (3133452) | 1099511609344 (1) | 40 | 40 | 40 | 18431 | NO_REDUCTION_WITHOUT_CHANGING_FIXED_POINT_WIDTH |

The width formula `max(1, maximum.bit_length())` is analytically
correct for representing an observed nonnegative maximum. The
maxima themselves are exhaustive observations over the contract
domain, not proofs outside that domain.

### Why possible reductions were rejected

- `coefficient_c0` and `horner_r3` reach `131,064`, which requires
  17 unsigned bits. `square` reaches `268,402,689`, which requires
  all 28 allocated bits. The normalized input, result-before-shift,
  and phase numerator also require their full allocated widths.
- C03 already narrows `coefficient_c1/c2/c3`, `horner_r1/r2`, and
  `mantissa_product` to the minimum observed unsigned widths.
- The 29-bit product has the largest absolute unused capacity
  (`268,357,677` representable values above its observed maximum),
  yet that maximum still needs 29 bits; its unused range is below
  the 29-bit ceiling and cannot eliminate another whole bit.
- `newton_correction`, `shift_pairs`, and `interval_case` have no
  explicit baseline allocation in the Python model. Their observed
  values require 30, 4, and 2 bits respectively; no previous-width
  reduction can be claimed for these implicit values.
- Narrowing fractional precision, moving row truncation, or changing
  rounding would alter the arithmetic rather than remove unused
  high storage bits, so those are outside this width-only search.

## Candidate comparison and evidence

| Candidate | Narrowed registers (baseline -> candidate) | Selected width budget | Reduction | Full-domain inputs | Max relative error | Failures / mismatches / precision violations |
|---|---|---:|---:|---:|---:|---:|
| C01_COEFFICIENT_WORDS | coefficient_c1 17->16, coefficient_c2 17->16, coefficient_c3 17->15 | 51 → 47 | 4 bits (7.843%) | 3,133,452 | 2.842614708013941614117521216687986806611850406336682228951484899913194E-8 | 0 / 0 / 0 |
| C02_COEFFICIENTS_AND_HORNER | coefficient_c1 17->16, coefficient_c2 17->16, coefficient_c3 17->15, horner_r1 17->16, horner_r2 17->16 | 85 → 79 | 6 bits (7.059%) | 3,133,452 | 2.842614708013941614117521216687986806611850406336682228951484899913194E-8 | 0 / 0 / 0 |
| C03_COEFFICIENTS_HORNER_PRODUCT | coefficient_c1 17->16, coefficient_c2 17->16, coefficient_c3 17->15, horner_r1 17->16, horner_r2 17->16, mantissa_product 30->29 | 115 → 108 | 7 bits (6.087%) | 3,133,452 | 2.842614708013941614117521216687986806611850406336682228951484899913194E-8 | 0 / 0 / 0 |

The candidates narrow 3, 5, and 6 named words respectively. C01
covers coefficient loads; C02 additionally narrows two Horner
outputs reused downstream; C03 additionally applies the smaller
width at every row of the mantissa-product accumulation. This
increases modeled arithmetic boundaries and associated overflow
checks, but does not measure circuit complexity.

All existing candidates remain valid for the reported scalar
pipeline evidence. C04 is **NOT FOUND**, so no C04 arithmetic path
or full-domain candidate run was fabricated or claimed.

## Resource impact and limitations

Any future safe width reduction could conditionally reduce a
reversible operand, carry/workspace, ancilla, or arithmetic circuit
cost. No such impact is measured here. Selected-word totals are not
simultaneously live storage, peak-live qubits, gate counts,
Toffoli/T-equivalent costs, verifier results, or competition scores.

The current model and candidate arithmetic are classical Python
models derived from the same reference lineage. The Decimal oracle
is independent for phase accuracy, but does not establish official
circuit behavior. Circuit mappings, liveness, reversible carry
semantics, cleanup, resource counter, and official verification are
not available.

## Reproduction

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m invsqrt_opt.candidate_width_search
```

The command re-runs the complete baseline range sweep and writes
deterministic JSON and Markdown artifacts. Runtime is intentionally
omitted from result content to keep byte-level regeneration stable.
Environment versions and all source/input SHA-256 values are in the
JSON artifact.

Relevant regression test command:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src pytest -q -p no:cacheprovider tests/test_candidate_width_search.py tests/test_candidate_resource_audit.py tests/test_full_domain_validation.py tests/test_reduced_width_arithmetic.py tests/test_reduced_width_experiment.py tests/test_precision_experiment.py tests/test_contract.py tests/test_reference_math.py tests/test_fixed_point.py tests/test_fixed_point_differential.py tests/test_c01_range_audit.py tests/test_register_width_analysis.py
```

Result: **381 passed, 0 failed, 0 skipped**.
