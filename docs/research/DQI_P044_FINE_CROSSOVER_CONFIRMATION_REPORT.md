# DQI-P044 - Fine-Grained Sparse Syndrome Crossover Confirmation

## 1. Executive summary

P044 ran five independent correctness-gated benchmark batches over 22 support
weights. It recorded 13,200 raw timing samples: 22 weights x 5 batches x 4
methods x 30 repetitions.

The measurements establish the following coarse bracket:

- Sparse end-to-end is clearly faster from 2816 through 3008.
- Weight 3040 is inconclusive under the preregistered practical-effect rule.
- Weight 3072 remains sparse-marginally faster.
- Weights 3088 through 3200 contain mixed batch directions or intervals that
  include 1; no exact crossover is established.
- Dense is clearly faster from 3216 through 4095.

The dense implementation becomes reliably faster at the first tested grid
point, **3216**. The evidence does not establish that a particular hybrid
threshold in the 3201-3215 interval is conservative or cross-process stable.
P044 therefore reports:

`CROSSOVER NOT RELIABLY ESTABLISHED`

## 2. Repository preflight

| Item | State |
|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` |
| Branch | `feat/dqi-decoder` |
| HEAD | `39bc592b3c0c8bd12f704a0053a6e66629bdeb5a` |
| Staged changes | None |
| Worktree | Pre-existing P034-B, P041 source/export changes, reports, tests, caches, and `src/invsqrt_opt/` remained |

P041, P042, P043, and P043-R1 identities passed before benchmarking:

| Artifact | SHA-256 |
|---|---|
| P041 `src/dqi_decoder/syndrome.py` | `f7ecc524c70156f4c364e3769aa24e8407831d0bb79be6969b9cdaf244d0ddb7` |
| P041 `src/dqi_decoder/field.py` | `de6653a968fddbed701e04706ce61a92a97d7f3c8daa502e40a3db1922a7bb94` |
| P041 sparse test | `135f09300c2cb08f13a0a3cf8f38a7ce9bf18ca7dc0c12eb9c1c6069e2a4c45f` |
| P042 harness | `eb4360176646164a5e313acd2d722887dab0005dd2a1e8dd13f398fa6402354c` |
| P042 raw JSON | `f9230876e9fe14d4a3aaef1f32c02e774f36ec18971887ae68f36d5a60084864` |
| P043 harness | `4496bd2311841293d972aa5612754c20f5950383e943a72b109e84686b59b9b8` |
| P043 raw JSON | `8e4105b3d0ea610424751eeb5fda3ddfd825d45859c9ab43968aa0b890a3e2d8` |

The reconciled P043 report agreed with all 37 raw result rows, all five batch
digests, and 20,000-resample bootstrap intervals. Batch 4's exact digest was
`f6dabbb3b0acd2cce6bbc7f99fd47e653d548dcac042f3fd739337ab75cd8d63`.

P044 created no P041-P043 changes.

## 3. P043/P044 methodology comparison

P043 used 37 weights at 32-step fine resolution and 5 batches. P044 uses 22
sorted, deduplicated weights: 13 primary weights from 3072 through 3264 at
16-step resolution, plus 14 anchors, 22 unique in total.

P044 uses one dense-to-sparse workload seed and one execution-order seed pair
per batch. Each batch uses 3 warm-ups and 30 interleaved timed repetitions for
four methods. Sparse core excludes conversion; conversion-only is a separate
timing; sparse end-to-end includes conversion plus sparse computation.

The P044 practical-effect threshold is **2% end-to-end speedup**:

- Sparse threshold: speedup greater than 1.02.
- Dense threshold: speedup lower than 1/1.02, approximately 0.98039.
- Results within approximately 2% and overlapping 1 are not assigned a
  practically meaningful classification.

## 4. Environment and correctness

| Item | Recorded value |
|---|---|
| OS | Linux 6.18.33.2 Microsoft WSL2, x86_64, glibc 2.43 |
| CPU | AMD Ryzen 5 5500H with Radeon Graphics |
| Python | CPython 3.14.4, GCC 15.2.0 |
| Timing clock | `time.perf_counter_ns()` |
| Batches | 5 sequential independent invocations |
| Warm-ups | 3 per method, weight, batch |
| Repetitions | 30 per method, weight, batch |

Correctness commands passed before timing:

| Command | Result |
|---|---|
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_sparse_syndrome` | 10 tests, 0 failures/errors/skips, 9.158 s |
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_syndrome` | 5 tests, 0 failures/errors/skips, 1.459 s |
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_p033_production_field_validation` | 6 tests, 0 failures/errors/skips, 32.820 s |
| `python -m py_compile benchmarks/dqi_decoder/benchmark_p044_fine_crossover.py` | Passed |

All 110 dense/sparse/oracle workload comparisons passed: 22 weights in each
of five batches, with exact dense/sparse equality and P033 `_ref_syndrome`
equality. Preflight workload digests were:

| Batch | Workload seed | Order seed | Digest |
|---:|---:|---:|---|
| 1 | 44045 | 55045 | `ee54eb41e471804c22af8e30706e9f7650a80f3516f6337b3ea8883b817e6930` |
| 2 | 44046 | 55046 | `23fdcb46ab29a017ab2d049d21dc2685304ebb1192b20760df41d960eab4eeae` |
| 3 | 44047 | 55047 | `7757037bed43c3b58eab383d77591dcfe8e9d6c76c6937becae4e22d207b6060` |
| 4 | 44048 | 55048 | `2e36fb170ce552f5a3ad16072bbf3bd83b59f8b10eee7ab7056bd50d8a582b63` |
| 5 | 44049 | 55049 | `d56b5360ab428dd1b942748c99a12cb8d04b2ce34ab30834860e46fd81d04586` |

## 5. Statistical methodology

The bootstrap is a 95% hierarchical paired percentile bootstrap:

- 20,000 resamples.
- Fixed seed: 44045.
- Batch clusters are sampled with replacement.
- Within each selected cluster, 30 paired repetition indices are sampled with
  replacement.
- The dense and sparse end-to-end observations remain paired by repetition.
- The estimate is dense median / sparse end-to-end median.

Classification is based on the median, 95% interval, all five batch directions,
and the preregistered 2% practical-effect threshold.

## 6. Complete per-weight results

Runtime values are pooled medians in milliseconds. CI is the 95%
end-to-end speedup interval.

| Weight | Dense | Core | End-to-end | Core speedup | End speedup | Batch end speedups | 95% CI | Classification |
|---:|---:|---:|---:|---:|---:|---|---|---|
| 2816 | 294.016 | 262.963 | 264.982 | 1.118 | 1.110 | 1.109,1.088,1.137,1.101,1.127 | 1.094-1.127 | SPARSE CLEARLY FASTER |
| 2944 | 293.347 | 274.872 | 275.267 | 1.067 | 1.066 | 1.070,1.074,1.063,1.055,1.067 | 1.058-1.074 | SPARSE CLEARLY FASTER |
| 3008 | 291.615 | 281.014 | 281.777 | 1.038 | 1.035 | 1.036,1.030,1.030,1.023,1.040 | 1.028-1.041 | SPARSE CLEARLY FASTER |
| 3040 | 294.307 | 284.639 | 286.936 | 1.034 | 1.026 | 1.025,1.023,1.021,1.033,1.025 | 1.019-1.034 | INCONCLUSIVE |
| 3072 | 297.350 | 290.967 | 292.787 | 1.022 | 1.016 | 1.016,1.012,1.015,1.010,1.014 | 1.007-1.023 | SPARSE MARGINALLY FASTER |
| 3088 | 295.409 | 290.480 | 290.864 | 1.017 | 1.016 | 1.013,0.999,1.020,1.011,1.015 | 1.003-1.032 | INCONCLUSIVE |
| 3104 | 295.249 | 291.974 | 293.372 | 1.011 | 1.006 | 1.005,0.993,1.014,1.039,1.010 | 0.995-1.023 | NO RELIABLE DIFFERENCE |
| 3120 | 295.508 | 292.454 | 292.244 | 1.010 | 1.011 | 1.001,0.999,1.022,1.038,0.999 | 0.998-1.033 | NO RELIABLE DIFFERENCE |
| 3136 | 294.512 | 294.188 | 294.517 | 1.001 | 1.000 | 0.997,0.995,0.989,1.016,1.001 | 0.987-1.020 | NO RELIABLE DIFFERENCE |
| 3152 | 295.161 | 297.539 | 297.398 | 0.992 | 0.992 | 0.994,0.984,0.985,1.025,0.996 | 0.979-1.011 | NO RELIABLE DIFFERENCE |
| 3168 | 295.728 | 298.948 | 298.384 | 0.989 | 0.991 | 0.998,0.978,0.985,1.022,0.988 | 0.980-1.009 | NO RELIABLE DIFFERENCE |
| 3184 | 294.430 | 299.762 | 301.059 | 0.982 | 0.978 | 0.985,0.979,0.976,0.979,0.979 | 0.969-0.990 | INCONCLUSIVE |
| 3200 | 292.035 | 298.834 | 300.467 | 0.977 | 0.972 | 0.975,0.975,0.981,0.966,0.976 | 0.965-0.983 | INCONCLUSIVE |
| 3216 | 293.531 | 301.634 | 303.680 | 0.973 | 0.967 | 0.971,0.958,0.971,0.961,0.974 | 0.959-0.975 | DENSE CLEARLY FASTER |
| 3232 | 292.586 | 302.847 | 304.635 | 0.966 | 0.960 | 0.967,0.961,0.949,0.966,0.968 | 0.952-0.968 | DENSE CLEARLY FASTER |
| 3248 | 291.871 | 303.799 | 304.165 | 0.961 | 0.960 | 0.961,0.965,0.955,0.955,0.963 | 0.950-0.965 | DENSE CLEARLY FASTER |
| 3264 | 290.691 | 302.517 | 305.049 | 0.961 | 0.953 | 0.958,0.945,0.951,0.951,0.955 | 0.943-0.958 | DENSE CLEARLY FASTER |
| 3328 | 290.075 | 309.278 | 310.760 | 0.938 | 0.933 | 0.932,0.927,0.924,0.935,0.940 | 0.927-0.939 | DENSE CLEARLY FASTER |
| 3456 | 290.788 | 323.583 | 324.453 | 0.899 | 0.896 | 0.903,0.882,0.884,0.896,0.909 | 0.889-0.905 | DENSE CLEARLY FASTER |
| 3584 | 290.849 | 334.195 | 336.469 | 0.870 | 0.864 | 0.865,0.853,0.855,0.866,0.872 | 0.857-0.870 | DENSE CLEARLY FASTER |
| 3840 | 289.310 | 357.253 | 359.881 | 0.810 | 0.804 | 0.810,0.797,0.800,0.805,0.811 | 0.798-0.810 | DENSE CLEARLY FASTER |
| 4095 | 287.773 | 380.543 | 382.850 | 0.756 | 0.752 | 0.754,0.739,0.752,0.754,0.765 | 0.744-0.758 | DENSE CLEARLY FASTER |

## 7. Crossover interpretation

- The last sparse-clearly-faster grid point is 3008.
- The last sparse-marginally-favorable grid point is 3072.
- The 3088-3200 grid region has intervals including 1 or batch directions that
  do not support a stable hybrid threshold.
- The first dense-clearly-faster grid point is 3216.
- The practical crossover cannot be located more precisely than the tested
  interval from 3072 through 3216, with the strongest unresolved region around
  3088-3200.

Batch 4 had a local dense/core timing anomaly at 3104-3168, but batch 5 and
the pooled analysis still placed this entire region near no reliable
difference. This reinforces the need for additional batches rather than
selecting a threshold from one high-density run.

Conversion remains approximately 0.27-0.43 ms at tested densities, much
smaller than the eventual core difference, so conversion overhead does not
explain the high-density dense advantage.

## 8. Practical significance and sensitivity

At 1%, 2%, and 5% practical thresholds, weights 2816-3008 remain sparse
favorable and weights 3216 onward remain dense favorable. The exact
classification at 3040 and 3088-3200 changes across thresholds, confirming
that these weights are not robust enough for a hybrid boundary.

A 2% advantage or disadvantage is large relative to conversion cost but is
not sufficient to establish a crossover threshold unless the adjacent grid
points and independent batch directions agree. They do not at 3088-3200.

## 9. Limitations

- Five batches on one WSL2 host are not evidence of cross-machine portability.
- Batch 4 is not independent of host scheduling effects in this environment.
- The finer grid is 16 support positions, not a continuous search.
- No memory allocation or RSS profiling was performed.
- The 20,000-resample bootstrap does not correct host-wide drift.
- P044 establishes classical Python timing only.

## 10. P045 decision gate

**B. ADDITIONAL BENCHMARKING REQUIRED**

The evidence shows a reproducible broad trend but not a stable, conservative
hybrid threshold. P045 should add more independent sessions and a finer grid
through 3088-3232 before a hybrid threshold is considered.

No hybrid implementation was created in P044.

## 11. P044 artifacts

- `benchmarks/dqi_decoder/benchmark_p044_fine_crossover.py`
- `benchmarks/dqi_decoder/results/P044_RAW_RESULTS.json`
- `docs/research/DQI_P044_FINE_CROSSOVER_CONFIRMATION_REPORT.md`

P044 script SHA-256:
`61ca1f6b3c6d72d0f4df024852591a5dfb3209691495e64552a53b08d9958dd7`

P044 raw JSON SHA-256:
`8c7368afaca4e4475e3794c0e73d41a1aaf8c2a81005643b7463e428aa973d8b`
