# DQI-P043 — Fine-Grained Sparse Syndrome Density Crossover Validation

## 1. Executive summary

P043 ran five independent correctness-gated benchmark batches over 37 support
weights. It recorded 22,200 raw timing samples: 37 weights x 5 batches x 4
methods x 30 repetitions.

The repeated experiment establishes a transition region rather than a single
threshold:

- At 2048, 2560, 2816, and 2944, sparse end-to-end remained faster in every
  batch.
- At 3072, the result was sparse-marginally-favorable: all five batch speedups
  were above 1, and the 95% paired-bootstrap percentile interval was
  1.007-1.045.
- From 3104 through 3168, confidence intervals crossed 1; those densities are
  classified **NO RELIABLE DIFFERENCE**.
- At 3200, the interval is just below 1 (0.971-0.999), but one batch slightly
  favors sparse and the measured effect is small; this remains **INCONCLUSIVE**
  as a practical result.
- At 3232, all five batch ratios are below 1 and the interval excludes 1
  (0.956-0.991), supporting **DENSE CLEARLY FASTER** at that tested weight.
  The median end-to-end runtime is about 4.1% higher for sparse than dense.
- From 3264 onward through 4095, sparse end-to-end was slower in every batch
  and the bootstrap intervals excluded 1. This region is **DENSE CLEARLY
  FASTER**.

The tested results move from sparse-favorable at 3072 to dense-favorable by
3232. The interval between those points, including the uncertain results at
3104-3200, does not identify a stable single crossover threshold. P043 does
not support selecting a hybrid threshold. P044 should repeat a targeted
3104-3232 sweep with more batches and paired bootstrap samples if hybrid
experimentation is authorized.

No hybrid implementation, quantum estimate, or official score claim was made.

## 2. Repository state and source hashes

Before P043:

| Item | State |
|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` |
| Branch | `feat/dqi-decoder` |
| HEAD | `39bc592b3c0c8bd12f704a0053a6e66629bdeb5a` |
| Staged changes | None |
| Tracked modifications | P034-B report, P041 `__init__.py`, P041 `syndrome.py` |
| Existing untracked work | P041/P042 reports and tests, P035 test, cache paths, `src/invsqrt_opt/` |

P041 implementation and P042 harness/result identities matched P041/P042
records:

| File | SHA-256 |
|---|---|
| `src/dqi_decoder/syndrome.py` | `f7ecc524c70156f4c364e3769aa24e8407831d0bb79be6969b9cdaf244d0ddb7` |
| `src/dqi_decoder/field.py` | `de6653a968fddbed701e04706ce61a92a97d7f3c8daa502e40a3db1922a7bb94` |
| `tests/dqi_decoder/test_sparse_syndrome.py` | `135f09300c2cb08f13a0a3cf8f38a7ce9bf18ca7dc0c12eb9c1c6069e2a4c45f` |
| P042 benchmark harness | `eb4360176646164a5e313acd2d722887dab0005dd2a1e8dd13f398fa6402354c` |
| P042 raw results | `f9230876e9fe14d4a3aaef1f32c02e774f36ec18971887ae68f36d5a60084864` |

The sparse-syndrome test hash is consistently recorded as
`135f09300c2cb08f13a0a3cf8f38a7ce9bf18ca7dc0c12eb9c1c6069e2a4c45f` in the
P043 source metadata, P042 raw results, and P042 report, and matches the
current test file. No P042 test/hash discrepancy is present.

P043 created:

- `benchmarks/dqi_decoder/benchmark_p043_density_crossover.py`
- `benchmarks/dqi_decoder/results/P043_RAW_RESULTS.json`
- `docs/research/DQI_P043_DENSITY_CROSSOVER_VALIDATION_REPORT.md`

After P043, no files were staged or committed. P041/P042 artifacts and
unrelated work were preserved. P043 did not modify `syndrome.py`,
`field.py`, or existing tests.

## 3. Environment and runtime metadata

| Item | Recorded value |
|---|---|
| OS | Linux 6.18.33.2 Microsoft WSL2, x86_64, glibc 2.43 |
| CPU | AMD Ryzen 5 5500H with Radeon Graphics |
| Python | CPython 3.14.4, GCC 15.2.0 |
| Reported physical memory | 10,351,149,056 bytes |
| Timing clock | `time.perf_counter_ns()` |
| Execution batches | 5 independent process invocations |
| Warm-ups | 3 per method, weight, batch |
| Repetitions | 30 per method, weight, batch |
| Total raw samples | 22,200 |

P043 used the same environment and host. Batch 1 initially used a benchmark
harness before a persistence metadata guard was corrected. Batch 1 timing,
workload, and source semantics were unchanged; batches 2-5 used the corrected
harness. The harness contains a JSON-metadata compatibility guard and
records each batch's script digest. Batch script hashes are listed below.

No peak memory measurement was performed.

## 4. Workload specification

Anchor weights:

```text
2048, 2560, 2816, 2944
```

Fine weights:

```text
3072, 3104, 3136, 3168, 3200, 3232, 3264, 3296, 3328, 3360, 3392,
3424, 3456, 3488, 3520, 3552, 3584, 3616, 3648, 3680, 3712, 3744,
3776, 3808, 3840, 3872, 3904, 3936, 3968, 4000, 4032, 4064, 4095
```

Each dense vector has exactly 4095 elements. Sparse entries contain exactly
the nonzero coordinates. Positions are unique and deterministic.

Workload seed for batch `b` is `43042 + b`; execution-order seed is
`43043 + b`. This produces batch workloads 43043 through 43047 and order
seeds 43044 through 43048.

| Batch | Workload seed | Order seed | Workload digest | Harness SHA-256 |
|---:|---:|---:|---|---|
| 1 | 43043 | 43044 | `b60e9c1820c0cdc996bdbfb29f8a22335b74ce2f6d961c62f7995f6ea89bc25f` | `6f6fee49d5f08fd3c7a496de963134195d389385aa57d60be6ccb43879b6553d` |
| 2 | 43044 | 43045 | `b8dde9d7b76a3f7ce411d0f39916b5cf52a8af5f338bd32bc18445f7cdaba560` | `4496bd2311841293d972aa5612754c20f5950383e943a72b109e84686b59b9b8` |
| 3 | 43045 | 43046 | `4b188431153c2ed7eb97bc64c54655db781f7634d912ef45d2a093328f1b4ef0` | `4496bd2311841293d972aa5612754c20f5950383e943a72b109e84686b59b9b8` |
| 4 | 43046 | 43047 | `f6dabbb3b0acd2cce6bbc7f99fd47e653d548dcac042f3fd739337ab75cd8d63` | `4496bd2311841293d972aa5612754c20f5950383e943a72b109e84686b59b9b8` |
| 5 | 43047 | 43048 | `ec6664b0f585644f9f4de99d636315aca306036fb538f7c9dd2c2aa937244e6a` | `4496bd2311841293d972aa5612754c20f5950383e943a72b109e84686b59b9b8` |

## 5. Correctness preflight

Required preflight commands passed:

| Command | Result |
|---|---|
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_sparse_syndrome` | 10 tests, 0 failures/errors/skips, 9.656 s |
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_syndrome` | 5 tests, 0 failures/errors/skips, 1.609 s |
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_p033_production_field_validation` | 6 tests, 0 failures/errors/skips, 34.252 s |

Before timing, all 37 workloads in each batch were compared exactly against:

1. `compute_dqi_syndrome(dense)`;
2. `compute_dqi_syndrome_sparse(entries)`;
3. dense/sparse representation equality.

All five batch preflights passed. Any mismatch would have stopped that batch.

## 6. Benchmark methodology

Exact benchmark command for batch `i`:

```text
PYTHONPATH=src python benchmarks/dqi_decoder/benchmark_p043_density_crossover.py --batch-index i
```

Each batch independently:

- generated its own deterministic workload;
- ran 3 warm-ups per method;
- shuffled/interleaved the method order per repetition;
- measured 30 repetitions per method;
- retained all raw nanosecond samples;
- separately reported dense, sparse core, conversion-only, and sparse
  end-to-end medians.

Primary decision metric:

```text
end-to-end speedup = dense median / sparse-end-to-end median
```

Core speedup is also reported separately:

```text
core speedup = dense median / sparse-core median
```

## 7. Statistical analysis

For each weight and method, P043 reports median, IQR, MAD, minimum, maximum,
and sample count. The requested 95% uncertainty method is a hierarchical paired
bootstrap:

- 20,000 resamples;
- confidence level 95%;
- seed 43044;
- percentile interval;
- resample five batches with replacement;
- within each resampled batch, resample 30 repetition indices with replacement;
- pair dense and sparse timings using matching repetition indices;
- divide the median dense timing by the median sparse end-to-end timing.

The raw confidence intervals are summary estimates, not formal guarantees.
The bootstrap does not remove WSL2 scheduling or host-load effects.
P043 did not preregister a numerical practical-effect threshold for the
classification labels. “Clearly faster” here denotes consistent direction
across batches and an interval excluding 1; it is not a general claim of
practical significance or portability.

## 8. Per-weight results

Values are median runtime in milliseconds. `CI` is the 95% paired-bootstrap
interval for end-to-end speedup. Batch speedups are batch 1 through batch 5.

| Weight | Dense | Core | Conversion | End-to-end | Core speedup | End speedup | Batch end speedups | CI | Classification |
|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| 2048 | 298.968 | 193.989 | 0.187 | 195.914 | 1.541 | 1.526 | 1.519,1.534,1.549,1.526,1.536 | 1.514-1.558 | SPARSE CLEARLY FASTER |
| 2560 | 300.201 | 243.688 | 0.219 | 244.528 | 1.232 | 1.228 | 1.226,1.235,1.257,1.227,1.222 | 1.215-1.252 | SPARSE CLEARLY FASTER |
| 2816 | 300.617 | 268.716 | 0.241 | 268.490 | 1.119 | 1.120 | 1.120,1.110,1.127,1.109,1.115 | 1.096-1.127 | SPARSE MARGINALLY FASTER |
| 2944 | 303.985 | 283.200 | 0.252 | 285.424 | 1.073 | 1.065 | 1.065,1.061,1.086,1.055,1.066 | 1.047-1.095 | SPARSE MARGINALLY FASTER |
| 3072 | 300.246 | 295.718 | 0.266 | 295.362 | 1.015 | 1.017 | 1.025,1.042,1.043,1.011,1.026 | 1.007-1.045 | SPARSE MARGINALLY FASTER |
| 3104 | 299.145 | 297.541 | 0.267 | 297.443 | 1.005 | 1.006 | 1.004,1.032,1.023,1.010,1.010 | 0.999-1.025 | NO RELIABLE DIFFERENCE |
| 3136 | 299.251 | 300.101 | 0.276 | 299.905 | 0.997 | 0.998 | 0.998,1.022,1.015,0.998,0.996 | 0.989-1.017 | NO RELIABLE DIFFERENCE |
| 3168 | 298.933 | 303.908 | 0.277 | 306.225 | 0.984 | 0.976 | 0.984,0.995,1.007,0.984,0.971 | 0.974-1.006 | NO RELIABLE DIFFERENCE |
| 3200 | 299.261 | 305.894 | 0.281 | 307.242 | 0.978 | 0.974 | 0.974,0.977,1.003,0.983,0.983 | 0.971-0.999 | INCONCLUSIVE |
| 3232 | 302.800 | 312.248 | 0.301 | 315.120 | 0.970 | 0.961 | 0.961,0.982,0.988,0.971,0.974 | 0.956-0.991 | DENSE CLEARLY FASTER |
| 3264 | 301.736 | 314.258 | 0.309 | 316.258 | 0.960 | 0.954 | 0.967,0.964,0.971,0.944,0.964 | 0.945-0.974 | DENSE CLEARLY FASTER |
| 3296 | 302.059 | 319.129 | 0.308 | 318.295 | 0.947 | 0.949 | 0.954,0.941,0.968,0.941,0.944 | 0.933-0.963 | DENSE CLEARLY FASTER |
| 3328 | 299.767 | 321.849 | 0.307 | 319.725 | 0.931 | 0.938 | 0.947,0.953,0.947,0.938,0.937 | 0.927-0.958 | DENSE CLEARLY FASTER |
| 3360 | 304.659 | 325.330 | 0.322 | 328.126 | 0.936 | 0.928 | 0.928,0.945,0.938,0.936,0.922 | 0.913-0.945 | DENSE CLEARLY FASTER |
| 3392 | 300.180 | 325.616 | 0.318 | 326.012 | 0.922 | 0.921 | 0.925,0.914,0.934,0.921,0.919 | 0.913-0.936 | DENSE CLEARLY FASTER |
| 3424 | 300.258 | 326.593 | 0.325 | 330.567 | 0.919 | 0.908 | 0.908,0.919,0.933,0.910,0.916 | 0.907-0.932 | DENSE CLEARLY FASTER |
| 3456 | 298.839 | 329.036 | 0.313 | 331.251 | 0.908 | 0.902 | 0.902,0.919,0.918,0.898,0.905 | 0.886-0.923 | DENSE CLEARLY FASTER |
| 3488 | 302.310 | 336.373 | 0.330 | 335.833 | 0.899 | 0.900 | 0.900,0.910,0.915,0.887,0.896 | 0.885-0.917 | DENSE CLEARLY FASTER |
| 3520 | 303.070 | 341.427 | 0.342 | 337.868 | 0.888 | 0.897 | 0.897,0.907,0.900,0.883,0.885 | 0.881-0.905 | DENSE CLEARLY FASTER |
| 3552 | 302.655 | 345.132 | 0.345 | 345.164 | 0.877 | 0.877 | 0.877,0.890,0.899,0.875,0.878 | 0.859-0.912 | DENSE CLEARLY FASTER |
| 3584 | 302.057 | 347.710 | 0.352 | 349.287 | 0.869 | 0.865 | 0.865,0.876,0.885,0.866,0.869 | 0.858-0.888 | DENSE CLEARLY FASTER |
| 3616 | 298.321 | 346.153 | 0.359 | 349.002 | 0.862 | 0.855 | 0.855,0.852,0.881,0.872,0.864 | 0.854-0.883 | DENSE CLEARLY FASTER |
| 3648 | 298.897 | 346.977 | 0.368 | 348.913 | 0.861 | 0.857 | 0.857,0.856,0.873,0.854,0.852 | 0.845-0.880 | DENSE CLEARLY FASTER |
| 3680 | 309.624 | 362.991 | 0.377 | 361.175 | 0.853 | 0.857 | 0.857,0.866,0.854,0.842,0.843 | 0.837-0.892 | DENSE CLEARLY FASTER |
| 3712 | 337.216 | 393.441 | 0.397 | 397.257 | 0.857 | 0.849 | 0.837,0.844,0.849,0.832,0.835 | 0.826-0.879 | DENSE CLEARLY FASTER |
| 3744 | 321.255 | 374.597 | 0.404 | 377.012 | 0.858 | 0.852 | 0.852,0.842,0.848,0.825,0.829 | 0.820-0.864 | DENSE CLEARLY FASTER |
| 3776 | 296.054 | 362.244 | 0.362 | 361.349 | 0.817 | 0.819 | 0.820,0.885,0.836,0.819,0.823 | 0.812-0.842 | DENSE CLEARLY FASTER |
| 3808 | 298.890 | 367.517 | 0.390 | 364.677 | 0.813 | 0.820 | 0.818,0.831,0.831,0.820,0.811 | 0.809-0.837 | DENSE CLEARLY FASTER |
| 3840 | 301.780 | 367.390 | 0.393 | 373.360 | 0.821 | 0.808 | 0.810,0.832,0.819,0.808,0.809 | 0.804-0.830 | DENSE CLEARLY FASTER |
| 3872 | 297.284 | 368.673 | 0.407 | 370.300 | 0.806 | 0.803 | 0.804,0.812,0.813,0.800,0.809 | 0.796-0.818 | DENSE CLEARLY FASTER |
| 3904 | 296.067 | 372.578 | 0.408 | 373.783 | 0.795 | 0.792 | 0.798,0.808,0.802,0.792,0.791 | 0.787-0.809 | DENSE CLEARLY FASTER |
| 3936 | 296.313 | 375.700 | 0.410 | 376.182 | 0.789 | 0.788 | 0.786,0.781,0.800,0.792,0.782 | 0.773-0.809 | DENSE CLEARLY FASTER |
| 3968 | 294.320 | 379.199 | 0.409 | 379.544 | 0.776 | 0.775 | 0.781,0.773,0.790,0.781,0.769 | 0.769-0.804 | DENSE CLEARLY FASTER |
| 4000 | 295.916 | 382.969 | 0.423 | 384.780 | 0.773 | 0.769 | 0.772,0.769,0.785,0.774,0.767 | 0.761-0.787 | DENSE CLEARLY FASTER |
| 4032 | 297.102 | 384.817 | 0.433 | 389.090 | 0.772 | 0.764 | 0.764,0.772,0.782,0.764,0.763 | 0.760-0.789 | DENSE CLEARLY FASTER |
| 4064 | 298.776 | 387.504 | 0.422 | 389.367 | 0.771 | 0.767 | 0.767,0.764,0.767,0.756,0.762 | 0.751-0.779 | DENSE CLEARLY FASTER |
| 4095 | 300.099 | 390.628 | 0.388 | 391.904 | 0.768 | 0.766 | 0.766,0.763,0.762,0.757,0.761 | 0.750-0.767 | DENSE CLEARLY FASTER |

The raw JSON contains all individual samples and batch summaries.

## 9. Independent batch comparison

All five batches produced materially consistent classifications in the low,
high, and obvious crossover-adjacent regions. At 3072 all batch speedups were
above 1. At 3104-3168 some batch ratios crossed 1, and bootstrap intervals
crossed 1. At 3200 one batch ratio exceeded 1 and the interval remained close
to 1. At 3232 all five batch ratios were below 1, although 3232 was not in the
P042/prespecified fine-grid core result.

The result supports an unresolved region, not a precise threshold. A practical
hybrid threshold should not be inferred because there is no stable advantage
band within the crossover region.

## 10. Crossover interpretation

The data narrow the crossover to roughly 3072-3232:

- Sparse marginal evidence remains at 3072.
- At 3104-3168 the confidence interval includes 1.
- At 3200 batch evidence is mixed.
- At 3232 and above dense is consistently favored.

This is a reproducible **crossing bracket**, but it is not a reproducible
single crossover point. P043 therefore does not establish a hybrid threshold.

## 11. Memory and operation counts

Peak host memory was not measured. Python allocation tracking and process RSS
were not used. Memory conclusions should not be inferred from object sizes.

Dense and sparse source operation counts remain source-derived and
environment-independent:

- Dense: 286,650 field additions and 286,650 base Horner multiplications,
  plus 508 field-multiplication calls for the 70 dense evaluation-point power
  generations, for 287,158 total dense field multiplication calls.
- Sparse: 70w field additions, 70w recurrence multiplications, plus
  position-dependent power-generation multiplication calls.

These counts are not CPU instructions or quantum resources.

## 12. Limitations

- Five batches on one host are stronger than P042 but do not establish
  cross-machine portability.
- The bootstrap is a WSL2-local repeated-run estimator.
- No process RSS or Python allocation peak was recorded.
- The raw benchmark JSON does not contain test-run logs, so the correctness
  preflight test counts and runtimes listed above cannot be independently
  corroborated from that artifact.
- Dense and sparse workloads used separate deterministic values per batch.
- 32-step fine resolution inside the crossover bracket is not finer enough
  to establish an exact threshold.
- A higher-resolution 3104-3232 sweep would still need independent sessions
  and statistical review.

## 13. Recommendation for P044

P044 should perform a targeted high-repetition crossover sweep at support
weights around 3104-3232, with at least as many independent batches and a
preregistered paired-bootstrap analysis. It should:

- add a finer subgrid;
- collect process-level RSS and optionally Python allocation tracking;
- retain per-batch environment and host-load metadata;
- use the same workload across dense/sparse comparisons;
- remain correctness-gated;
- not implement a hybrid threshold.

No hybrid threshold is justified by P043.
