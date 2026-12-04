# INVSQRT-005 — Independent Candidate Resource Audit

## Executive summary

All three candidates retain the INVSQRT-004 exhaustive computational
pass within the audited classical model. C03 has the largest
selected-word reduction (7 bits), but no candidate is a circuit
winner: live-register mapping and quantum resources remain unknown.
C03 is the preferred numerical candidate for the next scalar-model
step only; retain all three pending circuit-level evidence.

This is an independent source-and-artifact audit, not a repeat full
domain run, formal proof, official-verifier result, or resource count.

## INVSQRT-004 evidence audit

- Domain: `1..3,133,452` inclusive; `3,133,452` inputs.
- All candidate counts, stage mismatch counts, output mismatches,
  failure counts, and precision violations were independently checked
  against the JSON artifact and current candidate configuration.
- Candidate stages use bounded unsigned stores and row-checked
  product accumulation; out-of-width values raise instead of wrapping.
- Phase errors use the 70-digit Decimal oracle and repository
  `2^-24` relative criterion. All candidates have the same maximum
  error: `2.842614708013941614117521216687986806611850406336682228951484899913194e-8`.
- The source comparison covers 10 stage fields. Deterministic
  normalization removes only wall-clock/runtime/rate fields. The
  previously reported second run was not repeated for this audit.
- Baseline and candidate implementations share model lineage and
  coefficient-table logic; this is not an independent validation of
  official circuit semantics.

## Per-register width and range audit

Widths are represented unsigned bit counts. Ranges are inclusive.
Observed maxima come from exhaustive INVSQRT-004 narrowed-stage
extrema. For unchanged stages they are carried across the candidate
with the all-stage equality result checked.

| Candidate | Register | Baseline bits | Candidate bits | Reduction | Individual reduction | Signed | Baseline range | Candidate range | Observed max (input) | At candidate max? |
|---|---|---:|---:|---:|---:|---|---|---|---:|---|
| C01_COEFFICIENT_WORDS | coefficient_c1 | 17 | 16 | 1 | 5.882% | unsigned | 0..131071 | 0..65535 | 65025 (1) | No |
| C01_COEFFICIENT_WORDS | coefficient_c2 | 17 | 16 | 1 | 5.882% | unsigned | 0..131071 | 0..65535 | 43596 (1) | No |
| C01_COEFFICIENT_WORDS | coefficient_c3 | 17 | 15 | 2 | 11.765% | unsigned | 0..131071 | 0..32767 | 19499 (1) | No |
| C01_COEFFICIENT_WORDS | horner_r1 | 17 | 17 | 0 | 0.000% | unsigned | 0..131071 | 0..131071 | 43596 (1) | No |
| C01_COEFFICIENT_WORDS | horner_r2 | 17 | 17 | 0 | 0.000% | unsigned | 0..131071 | 0..131071 | 65025 (1) | No |
| C01_COEFFICIENT_WORDS | mantissa_product | 30 | 30 | 0 | 0.000% | unsigned | 0..1073741823 | 0..1073741823 | 268513234 (3012415) | No |
| C02_COEFFICIENTS_AND_HORNER | coefficient_c1 | 17 | 16 | 1 | 5.882% | unsigned | 0..131071 | 0..65535 | 65025 (1) | No |
| C02_COEFFICIENTS_AND_HORNER | coefficient_c2 | 17 | 16 | 1 | 5.882% | unsigned | 0..131071 | 0..65535 | 43596 (1) | No |
| C02_COEFFICIENTS_AND_HORNER | coefficient_c3 | 17 | 15 | 2 | 11.765% | unsigned | 0..131071 | 0..32767 | 19499 (1) | No |
| C02_COEFFICIENTS_AND_HORNER | horner_r1 | 17 | 16 | 1 | 5.882% | unsigned | 0..131071 | 0..65535 | 43596 (1) | No |
| C02_COEFFICIENTS_AND_HORNER | horner_r2 | 17 | 16 | 1 | 5.882% | unsigned | 0..131071 | 0..65535 | 65025 (1) | No |
| C02_COEFFICIENTS_AND_HORNER | mantissa_product | 30 | 30 | 0 | 0.000% | unsigned | 0..1073741823 | 0..1073741823 | 268513234 (3012415) | No |
| C03_COEFFICIENTS_HORNER_PRODUCT | coefficient_c1 | 17 | 16 | 1 | 5.882% | unsigned | 0..131071 | 0..65535 | 65025 (1) | No |
| C03_COEFFICIENTS_HORNER_PRODUCT | coefficient_c2 | 17 | 16 | 1 | 5.882% | unsigned | 0..131071 | 0..65535 | 43596 (1) | No |
| C03_COEFFICIENTS_HORNER_PRODUCT | coefficient_c3 | 17 | 15 | 2 | 11.765% | unsigned | 0..131071 | 0..32767 | 19499 (1) | No |
| C03_COEFFICIENTS_HORNER_PRODUCT | horner_r1 | 17 | 16 | 1 | 5.882% | unsigned | 0..131071 | 0..65535 | 43596 (1) | No |
| C03_COEFFICIENTS_HORNER_PRODUCT | horner_r2 | 17 | 16 | 1 | 5.882% | unsigned | 0..131071 | 0..65535 | 65025 (1) | No |
| C03_COEFFICIENTS_HORNER_PRODUCT | mantissa_product | 30 | 29 | 1 | 3.333% | unsigned | 0..1073741823 | 0..536870911 | 268513234 (3012415) | No |

## Aggregate width budgets

| Candidate | Selected baseline bits | Selected candidate bits | Selected reduction | Selected reduction % | Six-stage baseline inventory | Six-stage candidate inventory | Six-stage reduction | Six-stage reduction % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C01_COEFFICIENT_WORDS | 51 | 47 | 4 | 7.843% | 115 | 111 | 4 | 3.478% |
| C02_COEFFICIENTS_AND_HORNER | 85 | 79 | 6 | 7.059% | 115 | 109 | 6 | 5.217% |
| C03_COEFFICIENTS_HORNER_PRODUCT | 115 | 108 | 7 | 6.087% | 115 | 108 | 7 | 6.087% |

The original candidate budgets sum only the named narrowed words.
The six-stage inventory total adds unchanged audited words to a
common six-register comparison set. Both are scalar bit sums, not
simultaneously-live storage. Peak-live savings are **UNKNOWN**
because there is no circuit lifetime or reuse information.

## Candidate Pareto comparison

| Candidate | Domain correctness | Max relative error | Width reduction | Narrowed stages | Complexity trade-off | Pareto status |
|---|---|---:|---:|---:|---|---|
| C01_COEFFICIENT_WORDS | PASS | 2.842614708013941614117521216687986806611850406336682228951484899913194E-8 | 4 bits | 3 | Lower complexity, smaller measured scalar width reduction. | NON_DOMINATED |
| C02_COEFFICIENTS_AND_HORNER | PASS | 2.842614708013941614117521216687986806611850406336682228951484899913194E-8 | 6 bits | 5 | Intermediate width reduction and implementation scope. | NON_DOMINATED |
| C03_COEFFICIENTS_HORNER_PRODUCT | PASS | 2.842614708013941614117521216687986806611850406336682228951484899913194E-8 | 7 bits | 6 | Largest selected-word reduction; includes a narrowed product accumulator. | NON_DOMINATED |

There is no unique dominant candidate when implementation scope
is considered alongside width reduction. C03 is recommended for
further scalar numerical work because it saves the most selected
bits with no observed numerical regression. All three remain
experimental pending a canonical reversible-circuit mapping.

## Quantum resource impact: conditional, not measured

- The 4/6/7-bit selected-word reductions could reduce data qubits
  only under a direct one-bit-to-one-live-qubit mapping and only
  if no extra control, carry, or workspace bits offset the change.
- Narrower words may alter reversible multiplier, accumulation,
  and uncomputation costs; direction and magnitude require a
  concrete decomposition and resource counter.
- No peak-live qubit count, multiplier gate count, Toffoli/T
  equivalent count, ancilla count, cleanup cost, official verifier
  result, or competition score can be computed here.

## Limitations and next experiment

1. Exhaustive computational equality is evidence for the modeled
   classical pipeline, not formal proof or official-circuit parity.
2. The independent Decimal phase oracle validates output accuracy,
   but shared source/model lineage limits differential independence.
3. No simultaneous-liveness or register-reuse data exists.
4. Official verifier, scorer, circuit backend, reversible
   decomposition, and resource instrumentation are absent.
5. Next: obtain an owner-approved canonical circuit/register map,
   implement each candidate as a reversible circuit separately,
   prove cleanup and equivalence, then measure peak-live qubits and
   gate/T/Toffoli resources using the approved counter.

## Reproduction and tests

Audit and generate the result/report:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m invsqrt_opt.candidate_resource_audit
```

Run focused audit tests:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src pytest -q -p no:cacheprovider tests/test_candidate_resource_audit.py
```

Focused audit tests: **5 passed, 0 failed**.

Run all relevant INVSQRT-002/003/004 tests plus the new audit tests:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src pytest -q -p no:cacheprovider tests/test_candidate_resource_audit.py tests/test_full_domain_validation.py tests/test_reduced_width_arithmetic.py tests/test_reduced_width_experiment.py tests/test_precision_experiment.py tests/test_contract.py tests/test_reference_math.py tests/test_fixed_point.py tests/test_fixed_point_differential.py tests/test_c01_range_audit.py tests/test_register_width_analysis.py
```

Expanded relevant suite: **376 passed, 0 failed, 0 skipped**.

INVSQRT-004 full-domain results are audited, not recomputed by this
command. Source and preserved-input SHA-256 values are in the JSON.
