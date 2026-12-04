# INVSQRT-009 — Low-Overhead Fast-Path Candidate

**Decision: RETAIN C05_FASTPATH.**

## Preflight

- Repository: `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI`.
- Branch: `feat/invsqrt-optimization`.
- HEAD: `44f81ae566c71b5353ef98dcd0a0a31dd4613d55`.
- Upstream: `origin/feat/invsqrt-optimization`, 0 ahead / 0 behind.
- Required P008 deliverable digests and P007/earlier source and artifact digests verified before edits.
- At preflight, staged and tracked-modified paths were empty; existing untracked paths were preserved.

## Source-path hot spots and C05 design

P008's supported observations were: C04 made 1,280 fewer total profiled calls over 256 inputs but had +698 bytes median traced peak memory, while the bit-extraction-only timing interval crossed zero. These observations did not establish a single cause for C04's end-to-end slowdown.

| Scope | C03 | C04_OPS | C05_FASTPATH |
|---|---|---|---|
| Per input setup | Candidate type/ID checks; builds selected-width dict and checks; fixed precision constant | Linear candidate lookup; constructs precision and width/index dictionaries | No candidate lookup; reuses immutable precision; fixed module-level widths; uses lists instead of width/y-bit maps |
| Bit reads | Calls `_bit` at selector/delta/product rows and y-bit mapping | Builds 22-bit tuple and indexes it; direct y-bit mapping | Direct shifts/masks at C03 sites; no 22-bit cache |
| Arithmetic | Checked helpers, row-truncated products, bounded accumulators | Same semantics | Same checked helpers/order, truncation and register widths |
| Per-input objects | Lists, mappings, row tuples, result dataclass | More mappings and bit tuple | Keeps required arithmetic row/result objects; removes avoidable setup mappings |

C05 is an isolated evaluator. It does not replace C03 or modify C01–C04. There is no global mutable state. Input/domain checks and checked storage, subtraction, and product helpers remain in the path.

Measured P008 profile evidence and source observations motivate the optimization, but do not by themselves prove which setup costs dominate.

## Correctness

- Representative inputs checked: 4096; C04/C05 stage mismatch count: 0; pass: True.
- Exhaustive domain: 1..3133452; inputs evaluated: 3,133,452/3,133,452.
- Arithmetic failures: 0; intermediate mismatches: 0; output mismatches: 0; repeated execution mismatches: 0.
- Precision violations: 0; max relative error `2.842614708013941614117521216687986806611850406336682228951484899913194E-8` at input `2588411`; threshold `5.9604644775390625E-8`.
- Full-domain correctness pass: **True**.

## Controlled benchmark

- Python: `3.14.4` (CPython); platform `Linux-6.18.33.2-microsoft-standard-WSL2-x86_64-with-glibc2.43`; CPU `AMD Ryzen 5 5500H with Radeon Graphics`.
- Process configuration: 8 logical CPUs; affinity `[0, 1, 2, 3, 4, 5, 6, 7]`; GC enabled `True`; `PYTHONHASHSEED=random/default`.
- Seed: 20261204; 3 warm-ups and 30 measured repetitions per candidate; same evaluator wrapper; balanced, deterministically shuffled candidate orders.
- P002 historical 387 corpus and P008-derived 4,096-input stratified corpus are both included.
- Pre-timing stage equality and per-repetition output checksums are required. Dispatch, input building, oracle checks, and checksum sums are outside the timed window.

Input set SHA-256 digests (concatenated unsigned 32-bit big-endian input integers):

| Input set | Count | Unique | Min | Max | SHA-256 |
|---|---:|---:|---:|---:|---|
| `p002_historical_387` | 387 | 387 | 1 | 3133452 | `f7abeef42f42802705041c229fa868d2929cdc2ff7f593c4f46ed89ab2d9e304` |
| `stratified_random_4096` | 4096 | 4096 | 1 | 3133452 | `6d1c51c8278fc353629cbd950cfba289e84adc888d35e3abf21ba714bfdf251e` |

| Input set | Candidate | Median s | Mean s | Std dev s | Min s | Max s | IQR s | Median µs/input |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `p002_historical_387` | C03 | 0.021696 | 0.021861 | 0.000720 | 0.021031 | 0.024084 | 0.000602 | 56.062 |
| `p002_historical_387` | C04_OPS | 0.022898 | 0.023136 | 0.000892 | 0.021852 | 0.025133 | 0.000929 | 59.168 |
| `p002_historical_387` | C05_FASTPATH | 0.017460 | 0.017727 | 0.001050 | 0.016816 | 0.021400 | 0.000503 | 45.117 |

- p002_historical_387, C04_OPS vs C03: paired median +5.116%, mean +5.881%, 95% bootstrap interval [+4.504%, +7.829%].
- p002_historical_387, C05_FASTPATH vs C03: paired median -19.109%, mean -18.860%, 95% bootstrap interval [-20.642%, -18.690%].

| `stratified_random_4096` | C03 | 0.230305 | 0.237882 | 0.024378 | 0.219375 | 0.312433 | 0.012325 | 56.227 |
| `stratified_random_4096` | C04_OPS | 0.238370 | 0.243228 | 0.015723 | 0.231243 | 0.296999 | 0.008423 | 58.196 |
| `stratified_random_4096` | C05_FASTPATH | 0.182104 | 0.187107 | 0.015933 | 0.177125 | 0.249602 | 0.003400 | 44.459 |

- stratified_random_4096, C04_OPS vs C03: paired median +3.862%, mean +2.832%, 95% bootstrap interval [+3.032%, +5.666%].
- stratified_random_4096, C05_FASTPATH vs C03: paired median -20.517%, mean -21.046%, 95% bootstrap interval [-22.032%, -19.375%].

## Profiling and memory

| Candidate | Calls over profiled set | Candidate lookup calls | `_bit` calls | Median traced peak bytes |
|---|---:|---:|---:|---:|
| C03 | 83201 | 0 | 14080 | 8940 |
| C04_OPS | 81921 | 256 | 0 | 9638 |
| C05_FASTPATH | 62465 | 0 | 0 | 7408 |

cProfile counts/timings include profiler overhead and are not used in the primary benchmark. tracemalloc measures Python allocations for one call after collection, not process RSS. These observations are descriptive; none alone establishes causal latency attribution.

## Decision and limitations

**RETAIN C05_FASTPATH.** C05 is eligible for retention only if exhaustive correctness passes and both input-set confidence intervals establish at least a 2% runtime improvement over C03. C04 remains rejected based on P008.

C04 remains rejected for performance use per P008. No quantum gate, qubit, Toffoli/T, reversible depth, score, or verifier claim is made.

## Reproduction

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m invsqrt_opt.fastpath_candidate
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider tests/test_fastpath_candidate.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider tests/test_fixed_point.py tests/test_fixed_point_differential.py tests/test_precision_experiment.py tests/test_reduced_width_arithmetic.py tests/test_reduced_width_experiment.py tests/test_full_domain_validation.py tests/test_candidate_resource_audit.py tests/test_candidate_width_search.py tests/test_arithmetic_dag_analysis.py tests/test_candidate_performance_analysis.py tests/test_fastpath_candidate.py
```

Exhaustive validation is computational testing, not formal proof. The 4,096-input benchmark is a local microbenchmark and remains sensitive to host scheduling and runtime conditions.

Next direction: keep C03 as the reference and repeat this isolated candidate comparison on a second controlled host before considering broader use; do not infer circuit-level savings from Python timings.

## Source and input artifact SHA-256

| Kind | Path | SHA-256 |
|---|---|---|
| Source | `src/invsqrt_opt/arithmetic_dag_analysis.py` | `b2df8cde17614c89a713aeb2a880754c38ed30209bc56088ff2ad158a8173a38` |
| Source | `src/invsqrt_opt/candidate_performance_analysis.py` | `3326b3b6fe92de95e4768475319564410338bdb473a5a4c89bb54aa974fadd02` |
| Source | `src/invsqrt_opt/contract.py` | `89e4583d3ba2bd210db93cfc8af66a0609e6fb50ae9789c284c2d1bee904e52e` |
| Source | `src/invsqrt_opt/fastpath_candidate.py` | `ed5994a3c25fcf8ed781f8575ec5ef9eddf50c3a915b445f8659d71932a02245` |
| Source | `src/invsqrt_opt/fixed_point.py` | `f651488160143f8be71e8ac048ad55e64e4aa973fd859c2eca021e1a32ed6eb0` |
| Source | `src/invsqrt_opt/precision_experiment.py` | `9dcbd07eb1ce94e0e74f12b611abc18b9840fb2f838e9c4e78822ac32e6b8f16` |
| Source | `src/invsqrt_opt/reduced_width_arithmetic.py` | `2020324367fa2b0578559cb8c20d622a2b29acad2c6fc4da579410d83f459353` |
| Source | `src/invsqrt_opt/reference_math.py` | `0f803b0a7fbf11d2e4039e5dbc9e0f443dba3c2bf4c16512c9f2f4f94734a743` |
| Source | `tests/test_arithmetic_dag_analysis.py` | `b4f14fbfdc4bede7fcef3ed3bdcafdd2b845aa49e6d870a39d127d0588669862` |
| Source | `tests/test_candidate_performance_analysis.py` | `5a7d340d19d1c19ab7266685ff90c71b1efcd672742b486843bca97099da8aaf` |
| Source | `tests/test_fastpath_candidate.py` | `92ffd33260bc9dd10078a9376c1667c27ea6aad19fa26daf2b0cd312058e1262` |
| Input artifact | `docs/research/INVSQRT_004_FULL_DOMAIN_VALIDATION_REPORT.md` | `a683cc209758cf94d7751af844d5566375f121609fb82f758a5a6186108e31ab` |
| Input artifact | `docs/research/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_REPORT.md` | `de29eb6e6acda4b63b4f71a902bd131d40bb3b01b0e8913adadf0475bf4989dd` |
| Input artifact | `docs/research/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_REPORT.md` | `9c96707915fb4b85ca4d41672a8f6923042fe4e4ef95242748d2b789d49d13ee` |
| Input artifact | `docs/research/INVSQRT_007_ARITHMETIC_DAG_OPTIMIZATION_REPORT.md` | `daa9ecd440cd1ef7d25212421f2d2f2abc95d380e01880bc7ebf6b18760d3bd2` |
| Input artifact | `docs/research/INVSQRT_008_CANDIDATE_PERFORMANCE_REPORT.md` | `c63e5c8671c9a830edb5f937642f3c833dd7acd12489b6c087c924b4bb0e3d7c` |
| Input artifact | `results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json` | `fab9258397026b826f065004ea9118f868057ccdde26a42f35ac383ebf6bc2c9` |
| Input artifact | `results/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_RESULTS.json` | `abed4434c5502f26fa8b4518b8c2d95615201e338e844ec079f66e811c8e89dc` |
| Input artifact | `results/INVSQRT_004_FULL_DOMAIN_VALIDATION_RESULTS.json` | `e044f70c0d7c5315aae51ff623fc162184deef533fd96c8cba00bc18d110031a` |
| Input artifact | `results/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_RESULTS.json` | `e6e1553542e1bb6e3f819ea82c438d45679bd654a1e62ccdd08439f28cd1204a` |
| Input artifact | `results/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_RESULTS.json` | `c85cdeef7c76400b14a90409c80f604cda2ddcd6a92027b323bcb43b6901f14c` |
| Input artifact | `results/INVSQRT_007_ARITHMETIC_DAG_RESULTS.json` | `ba8cdc76c3f17f9a1b46fd8f24e443aaae977d1f90f46310c614c545731efbea` |
| Input artifact | `results/INVSQRT_008_CANDIDATE_PERFORMANCE_RESULTS.json` | `38f3db087f4969305c4b870ca05781244e548470608f59be507c3a5ba848fd92` |
