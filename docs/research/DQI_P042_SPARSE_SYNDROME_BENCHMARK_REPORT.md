# DQI-P042 — Controlled Sparse Syndrome Performance Experiment

## 1. Executive summary

P042 compared the unchanged dense syndrome function with the P041 sparse
candidate over all 16 preregistered support weights. All cases passed
correctness preflight before timing. The experiment used 3 warm-ups and 30
interleaved measured repetitions for each of four methods per weight.

On this machine and generated workload, sparse end-to-end medians were lower
than dense medians through weight 3072 (75.0% density), and higher at full
support (4095, 100%). At weight 3072 the median advantage was small and
overlaps the observed timing dispersion; it does not establish a reliable
crossover threshold. At full support, sparse end-to-end was materially
slower. Sparse core medians show the same coarse pattern.

The measurements support further investigation of a hybrid strategy, but do
not identify a production threshold. No peak-memory measurement, quantum
resource result, official DQI score, or quantum optimization claim is made.

## 2. Repository and environment

| Item | Recorded value |
|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` |
| Branch | `feat/dqi-decoder` |
| HEAD | `39bc592b3c0c8bd12f704a0053a6e66629bdeb5a` |
| Tracked modifications at start | `docs/research/DQI_P034B_EEA_SOURCE_REFINEMENT_PROOF.md`, `src/dqi_decoder/__init__.py`, `src/dqi_decoder/syndrome.py` |
| Staged changes at start | None |
| Pre-existing untracked paths | P035 test, P041 report/test, `src/dqi_decoder/__pycache__/`, `src/invsqrt_opt/`, `tests/__pycache__/`, `tests/dqi_decoder/__pycache__/` |
| OS | Linux 6.18.33.2 Microsoft WSL2, x86_64, glibc 2.43 |
| CPU | AMD Ryzen 5 5500H with Radeon Graphics |
| Python | CPython 3.14.4, GCC 15.2.0 |
| Reported physical memory | 10,351,149,056 bytes |

P041's implementation identity matched the P041 report before this
experiment:

| File | SHA-256 |
|---|---|
| `src/dqi_decoder/syndrome.py` | `f7ecc524c70156f4c364e3769aa24e8407831d0bb79be6969b9cdaf244d0ddb7` |
| `src/dqi_decoder/field.py` | `de6653a968fddbed701e04706ce61a92a97d7f3c8daa502e40a3db1922a7bb94` |
| `tests/dqi_decoder/test_sparse_syndrome.py` | `135f09300c2cb08f13a0a3cf8f38a7ce9bf18ca7dc0c12eb9c1c6069e2a4c45f` |

The benchmark harness SHA-256 is
`eb4360176646164a5e313acd2d722887dab0005dd2a1e8dd13f398fa6402354c`.
The raw results JSON SHA-256 is
`f9230876e9fe14d4a3aaef1f32c02e774f36ec18971887ae68f36d5a60084864`.

The initial worktree also contained the P041 tracked source/export changes
and the P034-B report modification shown above. All tracked modifications and
untracked paths were preserved. After P042, the only additions are its
benchmark harness, raw results, and this report. Nothing was staged or
committed.

## 3. P041 implementation identity and methods

The benchmark compares:

1. **Dense baseline:** `compute_dqi_syndrome(dense_vector)`.
2. **Sparse core:** `compute_dqi_syndrome_sparse(prepared_entries)`.
3. **Sparse end-to-end:** convert the dense vector to nonzero pairs, then run
   the sparse API.
4. **Conversion only:** scan the dense vector and form nonzero pairs.

The production functions and field implementation were not changed during
P042. Conversion cost is reported separately and is also included in
end-to-end cost.

## 4. Workload and seeds

- Support weights: `0, 1, 2, 4, 8, 16, 32, 35, 64, 128, 256, 512, 1024,
  2048, 3072, 4095`.
- Each dense input contains exactly 4095 valid GF(2¹²) elements.
- Sparse entries represent exactly the nonzero coordinates and are in
  ascending position order.
- Python `random.Random` seed: **42042**.
- Deterministic execution-order seed: **42043**.
- For weight 0, the input is empty/all zero. Weight 1 uses position 0.
  Weights 2 through 4094 include positions 0 and 4094; remaining positions
  are sampled uniquely. Weight 4095 includes every position.
- Values are generated in `1..4095`, so each selected position is nonzero.
- The same generated values and positions feed dense and sparse methods.
- SHA-256 of the canonical support-weight/entry manifest:
  `3488dfb4fe2b301c942e8a06e7565858c59b1e04eac7af0e683d43b59f7cd95e`.

The exact generation logic and all raw method samples are retained in
[benchmark_p042_sparse_syndrome.py](/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI/benchmarks/dqi_decoder/benchmark_p042_sparse_syndrome.py)
and [P042_RAW_RESULTS.json](/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI/benchmarks/dqi_decoder/results/P042_RAW_RESULTS.json).

## 5. Correctness preflight

Before any timing, the benchmark independently checked that each generated
sparse representation exactly reconstructs its dense input, then compared
the dense and sparse 70-element syndrome outputs for all 16 workload cases.
All 16 passed; a mismatch would abort before timing.

The requested preflight test commands also passed:

| Command | Result |
|---|---|
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_sparse_syndrome` | 10 tests; 0 failures, errors, or skips; 10.999 s |
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_syndrome` | 5 tests; 0 failures, errors, or skips; 2.065 s |
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_p033_production_field_validation` | 6 tests; 0 failures, errors, or skips; 34.786 s |

These are finite tests and workload checks, not a universal proof.

## 6. Benchmark methodology

Exact command:

```text
PYTHONPATH=src python benchmarks/dqi_decoder/benchmark_p042_sparse_syndrome.py
```

For each weight and each method, the harness performed 3 warm-ups and 30
timed repetitions using `time.perf_counter_ns()`. Methods were shuffled and
interleaved deterministically for each repetition. Inputs were constructed
once and reused for core measurements. End-to-end calls included dense-to-
sparse conversion and sparse API validation/computation; conversion-only did
not compute syndromes.

Each method's samples are summarized by median, linearly interpolated IQR
(Q3−Q1), and median absolute deviation (MAD). Speedup is the ratio of dense
median to sparse median, separately for core and end-to-end. Results below
are medians with IQR in parentheses, in milliseconds; speedup ratios are
dimensionless.

## 7. Results by support weight

| Weight | Density | Dense ms (IQR) | Sparse core ms (IQR) | Conversion ms median | Sparse end-to-end ms (IQR) | Core speedup | End-to-end speedup |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0.000000 | 216.023 (8.434) | 0.003 (0.015) | 0.083 | 0.091 (0.014) | 72722.813 | 2375.251 |
| 1 | 0.000244 | 215.929 (8.364) | 0.051 (0.026) | 0.084 | 0.124 (0.017) | 4278.270 | 1741.219 |
| 2 | 0.000488 | 306.078 (16.986) | 0.143 (0.028) | 0.091 | 0.232 (0.028) | 2142.701 | 1319.014 |
| 4 | 0.000977 | 293.528 (5.939) | 0.311 (0.027) | 0.087 | 0.394 (0.037) | 945.083 | 745.246 |
| 8 | 0.001954 | 296.444 (14.705) | 0.732 (0.036) | 0.087 | 0.810 (0.039) | 405.233 | 366.079 |
| 16 | 0.003907 | 292.120 (5.931) | 1.506 (0.066) | 0.087 | 1.579 (0.046) | 193.985 | 185.044 |
| 32 | 0.007814 | 292.331 (6.223) | 2.969 (0.108) | 0.088 | 3.050 (0.086) | 98.467 | 95.850 |
| 35 | 0.008547 | 291.936 (4.482) | 3.246 (0.108) | 0.088 | 3.301 (0.113) | 89.942 | 88.435 |
| 64 | 0.015629 | 294.025 (5.842) | 6.088 (0.127) | 0.092 | 6.202 (0.085) | 48.295 | 47.405 |
| 128 | 0.031258 | 294.399 (3.638) | 11.978 (0.332) | 0.098 | 12.124 (0.289) | 24.579 | 24.282 |
| 256 | 0.062515 | 293.721 (6.213) | 24.248 (0.482) | 0.109 | 24.263 (0.663) | 12.113 | 12.106 |
| 512 | 0.125031 | 294.204 (7.506) | 48.554 (1.339) | 0.123 | 48.629 (1.017) | 6.059 | 6.050 |
| 1024 | 0.250061 | 296.733 (7.520) | 96.909 (2.310) | 0.148 | 96.624 (2.193) | 3.062 | 3.071 |
| 2048 | 0.500122 | 301.079 (6.904) | 193.918 (2.961) | 0.226 | 194.750 (5.186) | 1.553 | 1.546 |
| 3072 | 0.750183 | 300.325 (18.096) | 290.437 (15.703) | 0.241 | 289.406 (11.248) | 1.034 | 1.038 |
| 4095 | 1.000000 | 289.912 (7.639) | 381.995 (10.325) | 0.238 | 382.497 (7.183) | 0.759 | 0.758 |

All 30 individual timings per method and weight are in the raw JSON. The
weight-0 core timing is near timer/scheduling noise scale; its enormous ratio
should not be interpreted as a stable practical speedup magnitude.

## 8. Statistical analysis and crossover

- Sparse core and end-to-end medians are lower at every sampled weight through
  3072. At 3072, the advantages are only about 3.4% and 3.8%, respectively,
  and the IQRs overlap substantially with the dense distributions. This is
  inconclusive for that high-density case.
- At 4095, sparse core and end-to-end medians are both about 1.32× the dense
  median, with a separation much larger than their within-run IQRs.
- The **descriptive median crossover is only bracketed between sampled
  weights 3072 and 4095** for this one workload and environment. No threshold
  was measured within that interval, and no confidence interval or
  cross-session replication was performed.
- At low support, sparse execution is substantially faster in these samples.
  Conversion-only medians range from about 0.083 to 0.241 ms. This overhead is
  small relative to dense baseline medians, but it matters for very small
  sparse kernels and is included in end-to-end results.
- Timing variability was visible, especially for dense and high-density
  cases. Interleaving reduces simple ordering bias but does not control
  WSL2 scheduling, CPU frequency/thermal state, or other system activity.
  MAD and IQR are descriptive dispersion measures, not inferential
  confidence bounds.

The results justify a focused follow-up density sweep and hybrid-strategy
investigation. They do not justify selecting or implementing a threshold.

## 9. Source-level operation counts

These counts are derived from the current source, not measured CPU
instructions:

- Dense syndrome arithmetic: 286,650 field `multiply` calls and 286,650
  field `add` calls, plus 508 multiplication calls inside the 70
  `power(alpha, i+1)` calls. Thus total dense multiplication calls including
  power generation are 287,158.
- Sparse arithmetic for `w` nonzero coordinates: 70w field additions,
  70w field multiplications for initial/recurrence contributions, plus
  `sum(popcount(j) + bit_length(j) - 1)` power-generation multiplications
  over positive positions `j` (zero for `j=0`).
- The raw JSON includes per-weight sparse and dense counts. These counts do
  not equal CPU instructions and do not account for Python validation,
  allocation, or interpreter overhead.

## 10. Memory

Peak host memory was **not measured**. The benchmark avoids memory
instrumentation because Python allocation tracing and process RSS have
different scopes and instrumentation can distort execution. The raw JSON
records this omission. No memory comparison is inferred from tuple/list
sizes.

## 11. Reproducibility and limitations

Reproduce from the recorded commit/worktree and Python environment with:

```text
PYTHONPATH=src python benchmarks/dqi_decoder/benchmark_p042_sparse_syndrome.py
```

The script defaults to 3 warm-ups and 30 repetitions and refuses to overwrite
an existing results file. It records branch/HEAD, runtime/OS/CPU, source
hashes, fixed seeds, support weights, workload digest, raw nanosecond samples,
and summaries. The exact raw artifact is
[P042_RAW_RESULTS.json](/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI/benchmarks/dqi_decoder/results/P042_RAW_RESULTS.json).

Limitations:

- One machine, one Python build, and one generated vector per weight.
- No between-session replication, confidence intervals, or finer sweep near
  the high-density crossover.
- No peak-memory measurement.
- P041's sparse function validates the entire sparse input on every call;
  this is included in core and end-to-end timings.
- Dense-to-sparse conversion is a full 4095-element scan; this is included
  only in end-to-end timing and separately reported.
- Results are classical Python software measurements. They are not quantum
  circuit, gate, qubit, or official score results.

## 12. Recommendation for P043

**P043 — Replicated High-Density Crossover and Memory Study.** Use several
deterministic workload seeds and a finer support sweep between 3072 and 4095,
with independent benchmark sessions and a preregistered uncertainty method.
Measure memory with a clearly scoped process-level method separately from
timing. Only after that evidence should a hybrid density threshold be
considered; do not implement a hybrid in P043 unless separately authorized.
