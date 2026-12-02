# DQI-P045 - Independent-Session Sparse Syndrome Crossover Validation

## 1. Executive summary

P045 ran five fresh Python benchmark sessions over 28 preregistered support
weights. It recorded 16,800 raw timing samples: 28 weights x 5 sessions x 4
methods x 30 repetitions.

The independent sessions substantially reproduce the P044 transition:

- Sparse remains favorable through 3096.
- Weights 3104 through 3144 are near neutral or inconclusive.
- The pooled result becomes dense-marginal at 3160 and remains dense-favorable
  through 3192.
- Weights 3200-3216 remain in a narrow uncertain band under the 2%
  practical-effect threshold.
- Dense is clearly faster at 3224, 3232, 3240, 3264, 3328, and 4095.
  Weight 3248 is inconclusive, so the dense-clear region is not continuous
  at every tested weight.

P045 therefore narrows the possible crossover to a region around
**3160-3224**, but does not establish a stable, conservative threshold. The
five-session evidence is stronger than P044 but remains insufficient for a
hybrid implementation proposal.

## 2. P044 background and objective

P044 found a broad 3072-3216 transition, with sparse marginal at 3072 and
dense clear from 3216. P045 preregistered an 8-position grid from 3088-3232,
plus 3008, 3040, 3072, 3080, 3240, 3248, 3264, 3328, and 4095.

The objective was to determine whether the transition is reproducible across
fresh process sessions on the available machine.

## 3. Repository preflight

| Item | State |
|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` |
| Branch | `feat/dqi-decoder` |
| HEAD | `39bc592b3c0c8bd12f704a0053a6e66629bdeb5a` |
| Staged changes | None |
| P041-P044 artifacts | Preserved unchanged |

P041-P044 identities matched their reports:

| Artifact | SHA-256 |
|---|---|
| P041 syndrome implementation | `f7ecc524c70156f4c364e3769aa24e8407831d0bb79be6969b9cdaf244d0ddb7` |
| P041 field implementation | `de6653a968fddbed701e04706ce61a92a97d7f3c8daa502e40a3db1922a7bb94` |
| P041 sparse test | `135f09300c2cb08f13a0a3cf8f38a7ce9bf18ca7dc0c12eb9c1c6069e2a4c45f` |
| P042 benchmark harness | `eb4360176646164a5e313acd2d722887dab0005dd2a1e8dd13f398fa6402354c` |
| P042 raw results | `f9230876e9fe14d4a3aaef1f32c02e774f36ec18971887ae68f36d5a60084864` |
| P042 benchmark report | `f7e4f13f9dc28db498dcbdad92893a4463d76f38807df3a62db6eab797720f70` |
| P043 benchmark harness | `4496bd2311841293d972aa5612754c20f5950383e943a72b109e84686b59b9b8` |
| P043 raw results | `8e4105b3d0ea610424751eeb5fda3ddfd825d45859c9ab43968aa0b890a3e2d8` |
| P043 reconciled report | `5688698e46ee89dec992d90aaae5502f125560ff9098d19b2e98bc7011660594` |
| P044 benchmark harness | `61ca1f6b3c6d72d0f4df024852591a5dfb3209691495e64552a53b08d9958dd7` |
| P044 raw results | `8c7368afaca4e4475e3794c0e73d41a1aaf8c2a81005643b7463e428aa973d8b` |
| P044 report | `5139b016a49cbe791c95d1f7b72d3fdeefbc9016bdef9db0708e0777a4f88ccc` |

P044 had five completed batches, 22 support weights, 13,200 timing samples,
and a 2% practical-effect threshold. P044 report values matched raw results.

## 4. Preregistered workloads

Fine weights:

`3088, 3096, 3104, 3112, 3120, 3128, 3136, 3144, 3152, 3160, 3168, 3176,
3184, 3192, 3200, 3208, 3216, 3224, 3232`

Anchor weights:

`3008, 3040, 3072, 3080, 3240, 3248, 3264, 3328, 4095`

Sorted unique set: 28 weights.

Every dense vector contains 4095 valid GF(2^12) values. Sparse entries contain
exactly the nonzero positions and values, with unique positions. The dense and
sparse representations were identical in every preflight.

## 5. Independent sessions

| Session | Workload seed | Order seed | PID | Status |
|---:|---:|---:|---:|---|
| 1 | 46041 | 56041 | 14914 | complete |
| 2 | 46042 | 56042 | 17776 | complete |
| 3 | 46043 | 56043 | 20775 | complete |
| 4 | 46044 | 56044 | 23538 | complete |
| 5 | 46045 | 56045 | 26278 | complete |

The PID values above are session identities only and do not imply independent
hardware. All sessions ran on the same available WSL2 host, sequentially, each
in a fresh Python process.

Environment:

| Item | Recorded value |
|---|---|
| OS | Linux 6.18.33.2 Microsoft WSL2, x86_64, glibc 2.43 |
| CPU | AMD Ryzen 5 5500H with Radeon Graphics |
| Python | CPython 3.14.4, GCC 15.2.0 |
| Timing clock | `time.perf_counter_ns()` |
| Warm-ups | 3 per method, weight, session |
| Repetitions | 30 per method, weight, session |

## 6. Correctness gate

Pre-timing commands passed:

| Command | Result |
|---|---|
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_sparse_syndrome` | 10 passed |
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_syndrome` | 5 passed |
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_p033_production_field_validation` | 6 passed |

Every P045 session workload was checked against:

1. `compute_dqi_syndrome(dense)`;
2. `compute_dqi_syndrome_sparse(entries)`;
3. P033 `_ref_syndrome(entries)`;
4. exact dense/sparse representation equality.

All 140 session-weight oracle comparisons passed.

The P045 raw JSON retains the preflight command names, session-level pass flags,
and dense/sparse/oracle outcome fields, but it does not retain unittest logs,
individual test names, or test runtimes. Consequently, the 10/5/6 test counts
are reproducible in this audit only as P045's recorded execution outcomes:
they cannot be independently proven from the timing JSON alone. Re-running
those test commands would be a separate test reproduction, not a benchmark
timing rerun.

Workload digests:

| Session | Workload digest |
|---:|---|
| 1 | `1f19ac4621dbcb1ea24fa9710aa8a7ee7d491cb20060f460d4a3f1f8c7c54f20` |
| 2 | `2c14a567753ca370d05923119983d5de5de40147ca257ae0cd62e54fdd4554e2` |
| 3 | `bcb0d869cd332793f3f9b13cd242131544e88b8e7be0ab6a9e5fc334abef6b72` |
| 4 | `43d4de7f49a02bf998555cb480fcd8024c01369c18a690abc2f7f14c6d01fd7c` |
| 5 | `d1f3e8c63566d130eb4a8cf77f717bea329847955663be71814564bc4a3fb1f2` |

## 7. Statistical methodology

For every weight and method, P045 reports median, mean, minimum, maximum,
IQR, MAD, and sample count.

End-to-end speedup is:

`dense median / sparse end-to-end median`

The P044 2% practical threshold is unchanged:

- Sparse practical: speedup above 1.02.
- Dense practical: speedup below 1/1.02.

The 95% confidence interval is a hierarchical paired percentile bootstrap:

- 20,000 resamples.
- Fixed seed: 46041.
- Outer sampling: five sessions with replacement.
- Inner sampling: 30 paired repetition indices with replacement in each
  selected session.
- Estimate: median(dense) / median(sparse end-to-end).

Individual repetitions are not treated as independent sessions.

## 8. Complete per-weight results

Runtime values are pooled medians. Batch values are all five individual session
speedups.

| Weight | Dense ms | Core ms | Conversion ms | End ms | Core speed | End speed | Session speedups | 95% CI | Classification |
|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| 3008 | 294.339 | 281.690 | 0.222 | 282.139 | 1.045 | 1.043 | 1.040,1.045,1.042,1.041,1.042 | 1.038-1.048 | SPARSE CLEARLY FASTER |
| 3040 | 294.352 | 285.317 | 0.230 | 285.565 | 1.032 | 1.031 | 1.028,1.026,1.038,1.022,1.024 | 1.022-1.038 | SPARSE CLEARLY FASTER |
| 3072 | 295.662 | 288.450 | 0.234 | 289.971 | 1.025 | 1.020 | 1.036,1.026,1.018,1.015,1.015 | 1.013-1.027 | SPARSE MARGINALLY FASTER |
| 3080 | 295.829 | 289.766 | 0.239 | 290.260 | 1.021 | 1.019 | 1.016,1.022,1.019,1.018,1.030 | 1.013-1.025 | SPARSE MARGINALLY FASTER |
| 3088 | 295.193 | 290.019 | 0.244 | 290.389 | 1.018 | 1.017 | 1.001,1.018,1.017,1.016,1.012 | 1.009-1.020 | SPARSE MARGINALLY FASTER |
| 3096 | 295.236 | 290.476 | 0.244 | 291.695 | 1.016 | 1.012 | 1.020,1.000,1.012,1.016,1.009 | 1.004-1.018 | SPARSE MARGINALLY FASTER |
| 3104 | 295.880 | 292.482 | 0.249 | 293.412 | 1.012 | 1.008 | 1.001,1.005,1.021,1.001,1.001 | 0.998-1.016 | NO RELIABLE DIFFERENCE |
| 3112 | 296.254 | 294.508 | 0.251 | 294.737 | 1.006 | 1.005 | 0.995,1.027,1.015,1.009,0.997 | 0.996-1.018 | NO RELIABLE DIFFERENCE |
| 3120 | 295.216 | 292.801 | 0.257 | 292.603 | 1.008 | 1.009 | 1.003,1.021,1.013,1.004,1.003 | 1.001-1.019 | SPARSE MARGINALLY FASTER |
| 3128 | 295.371 | 294.275 | 0.263 | 294.189 | 1.004 | 1.004 | 1.001,1.009,1.002,1.000,1.011 | 0.999-1.010 | NO RELIABLE DIFFERENCE |
| 3136 | 294.367 | 294.508 | 0.264 | 293.786 | 1.000 | 1.002 | 1.006,1.001,1.006,1.003,0.997 | 0.998-1.008 | NO RELIABLE DIFFERENCE |
| 3144 | 295.345 | 294.600 | 0.274 | 295.181 | 1.003 | 1.001 | 0.996,0.992,1.002,0.997,0.998 | 0.994-1.005 | NO RELIABLE DIFFERENCE |
| 3152 | 294.687 | 295.837 | 0.272 | 296.727 | 0.996 | 0.993 | 0.991,0.999,0.998,0.990,0.981 | 0.986-1.000 | NO RELIABLE DIFFERENCE |
| 3160 | 294.622 | 296.398 | 0.279 | 297.501 | 0.994 | 0.990 | 0.992,0.993,0.994,0.991,0.975 | 0.980-0.996 | DENSE MARGINALLY FASTER |
| 3168 | 295.336 | 297.558 | 0.282 | 298.269 | 0.993 | 0.990 | 0.990,0.990,0.990,0.989,0.987 | 0.986-0.994 | DENSE MARGINALLY FASTER |
| 3176 | 294.338 | 298.236 | 0.285 | 298.866 | 0.987 | 0.985 | 0.985,0.988,0.989,0.977,0.980 | 0.978-0.990 | DENSE MARGINALLY FASTER |
| 3184 | 294.872 | 298.830 | 0.281 | 298.699 | 0.987 | 0.987 | 0.985,0.987,0.996,0.982,0.979 | 0.979-0.994 | DENSE MARGINALLY FASTER |
| 3192 | 294.581 | 299.059 | 0.288 | 300.433 | 0.985 | 0.981 | 0.978,0.976,0.984,0.981,0.983 | 0.976-0.986 | DENSE MARGINALLY FASTER |
| 3200 | 294.606 | 299.931 | 0.294 | 300.826 | 0.982 | 0.979 | 0.973,0.980,0.989,0.985,0.976 | 0.975-0.987 | INCONCLUSIVE |
| 3208 | 293.880 | 300.750 | 0.292 | 301.234 | 0.977 | 0.976 | 0.977,0.985,0.971,0.971,0.971 | 0.971-0.982 | INCONCLUSIVE |
| 3216 | 294.904 | 302.517 | 0.303 | 302.549 | 0.975 | 0.975 | 0.970,0.981,0.974,0.973,0.984 | 0.970-0.982 | INCONCLUSIVE |
| 3224 | 293.970 | 301.974 | 0.299 | 302.739 | 0.973 | 0.971 | 0.968,0.972,0.975,0.965,0.974 | 0.966-0.976 | DENSE CLEARLY FASTER |
| 3232 | 294.176 | 302.628 | 0.305 | 303.933 | 0.972 | 0.968 | 0.962,0.968,0.972,0.970,0.966 | 0.964-0.974 | DENSE CLEARLY FASTER |
| 3240 | 295.092 | 302.997 | 0.306 | 304.723 | 0.974 | 0.968 | 0.967,0.967,0.971,0.968,0.970 | 0.963-0.972 | DENSE CLEARLY FASTER |
| 3248 | 296.453 | 305.162 | 0.329 | 307.264 | 0.971 | 0.965 | 0.941,0.965,0.965,0.961,0.956 | 0.955-0.986 | INCONCLUSIVE |
| 3264 | 295.832 | 307.485 | 0.327 | 307.770 | 0.962 | 0.961 | 0.965,0.968,0.966,0.955,0.939 | 0.941-0.967 | DENSE CLEARLY FASTER |
| 3328 | 297.658 | 315.497 | 0.334 | 315.745 | 0.943 | 0.943 | 0.939,0.948,0.956,0.945,0.942 | 0.933-0.952 | DENSE CLEARLY FASTER |
| 4095 | 291.389 | 384.855 | 0.344 | 385.547 | 0.757 | 0.756 | 0.758,0.760,0.759,0.751,0.751 | 0.751-0.760 | DENSE CLEARLY FASTER |

## 9. Crossover interpretation

P045 confirms sparse end-to-end advantage at 3008-3096. The transition is not
uniform: 3120 is pooled sparse-marginal despite adjacent points crossing 1,
while 3152 is no reliable difference.

The reproducible dense side begins as dense-marginal at 3160-3192. The
3200-3216 band remains uncertain and is not a suitable threshold. Dense is
clearly faster at 3224 and remains clear through 3232, 3240, 3264, 3328, and
4095. Weight 3248 is inconclusive because batch dispersion widened the
bootstrap interval.

The possible crossover bracket is approximately **3152-3224**, broader than
a production threshold and concentrated in a 72-weight interval.

## 10. Practical effect and conversion overhead

Sparse is practically meaningful below 3104, though P045 classification varies
between clearly faster and marginal/no reliable difference near 3104.

Dense is practically meaningful from 3224 in the fine grid and strongly
practical at high anchors. Conversion remains below approximately 0.31 ms at
the crossover weights, so conversion overhead does not explain the high-density
dense advantage.

## 11. Limitations

- Five fresh processes are stronger session evidence than P044, but all use
  the same WSL2 host and processor.
- Session PID and process identity do not establish hardware independence.
- Host scheduling and thermal effects remain possible.
- 16- or 8-position resolution is insufficient for a universal threshold.
- Memory/RSS and allocation tracking were not performed.
- The bootstrap estimates local run variability, not cross-machine variability.

## 12. Final decision

**B. More independent-session benchmarking is required.**

P045 strengthens the broad dense-versus-sparse transition and independently
identifies an uncertain 3200-3216 region. It does not establish a conservative
hybrid threshold. P045 does not implement hybrid dispatch.

## 13. P045 artifacts

- `benchmarks/dqi_decoder/benchmark_p045_independent_sessions.py`
- `benchmarks/dqi_decoder/results/P045_RAW_RESULTS.json`
- `docs/research/DQI_P045_INDEPENDENT_SESSION_CROSSOVER_REPORT.md`

P045 benchmark harness SHA-256:
`54fa273d8ce7a6b584c4e34f4cc8f484f858c848f6d92d974316614a5a5c4c5f`

P045 raw results SHA-256:
`66ac235203f641c3ce8e8d28eba77ddcc732e86089006745699e819b9fd763d1`
