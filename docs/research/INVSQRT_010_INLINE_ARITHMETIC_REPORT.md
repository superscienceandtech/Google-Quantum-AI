# INVSQRT-010 — C06 Inline Arithmetic Fast-Path

**Decision: RETAIN C06_INLINE_ARITHMETIC.**

## Preflight

- Repository: `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI`.
- Branch: `feat/invsqrt-optimization`.
- HEAD: `44f81ae566c71b5353ef98dcd0a0a31dd4613d55`.
- Upstream: `origin/feat/invsqrt-optimization`, 0 ahead / 0 behind.
- P009 four deliverable hashes and all recorded P009 source/input artifact hashes verified before edits.
- Existing untracked work and caches preserved; no staged or tracked modifications at preflight.

## Hot-path evidence and C06 changes

- C05 made 62,465 calls over 256 inputs, versus C03 83,201 and C04 81,921.
- C05 truncated_product was called 1,280 times, 5 calls per input, and dominated cumulative helper time in the profile.
- C05 store_unsigned was called 4,352 times (17 per input); unsigned_subtract 1,024 times (4 per input).
- C05 traced median peak allocation was 7,408 bytes per call; P009 measured C05 about 19-21% faster than C03.

cProfile cumulative timings support focusing on generic product helper dispatch and its repeated per-row validation, but instrumentation overhead and nested cumulative times do not establish causal wall-time attribution.

C06 is separate from C03–C05. It inlines checked arithmetic at the C05 call sites, retains input and arithmetic failure checks, and preserves row order and truncation. No global mutable state or caching is used.

The isolated C06 evaluator duplicates C05's arithmetic flow so the selected operations can be inlined and compared without changing the preserved baseline. This increases maintenance cost; C06 is an experimental candidate, not a replacement for C03/C05 or a production default.

## Correctness

- Representative inputs: 4096; intermediate mismatch count: 0; pass: True.
- Exhaustive inputs: 3,133,452/3,133,452.
- Arithmetic failures: 0; overflow/underflow mismatches: 0; stage mismatches: 0; output mismatches: 0; repeat mismatches: 0.
- Precision violations: 0; maximum relative error `2.842614708013941614117521216687986806611850406336682228951484899913194E-8` at input `2588411`; limit `5.9604644775390625E-8`.
- Exhaustive pass: **True**. This is computational testing, not formal proof.

## Controlled benchmark

- Python `3.14.4` (CPython); platform `Linux-6.18.33.2-microsoft-standard-WSL2-x86_64-with-glibc2.43`; CPU `AMD Ryzen 5 5500H with Radeon Graphics`.
- Seed 20261204; 3 warmups and 30 measured repetitions/candidate; balanced four-candidate ordering; identical inputs and timer wrapper.
- Input corpus digests use concatenated unsigned 32-bit big-endian integers.

| Corpus | Candidate | Median s | Mean s | Std dev s | Min s | Max s | IQR s | Median µs/input |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `p002_historical_387` | C03 | 0.022489 | 0.022584 | 0.000968 | 0.021076 | 0.026351 | 0.000930 | 58.110 |
| `p002_historical_387` | C04_OPS | 0.023398 | 0.023414 | 0.000829 | 0.022132 | 0.026315 | 0.000970 | 60.459 |
| `p002_historical_387` | C05_FASTPATH | 0.018037 | 0.018019 | 0.000548 | 0.017076 | 0.019586 | 0.000650 | 46.607 |
| `p002_historical_387` | C06_INLINE_ARITHMETIC | 0.012236 | 0.012270 | 0.000370 | 0.011465 | 0.012826 | 0.000564 | 31.616 |
- `p002_historical_387` C05_FASTPATH vs C03: paired median -20.327%; mean -20.143%; 95% bootstrap CI [-20.990%, -19.388%].
- `p002_historical_387` C06_INLINE_ARITHMETIC vs C03: paired median -45.051%; mean -45.589%; 95% bootstrap CI [-46.385%, -44.601%].
- `p002_historical_387` C06_INLINE_ARITHMETIC vs C05_FASTPATH: paired median -31.735%; mean -31.876%; 95% bootstrap CI [-32.433%, -31.006%].

| `stratified_random_4096` | C03 | 0.231897 | 0.234343 | 0.010701 | 0.223326 | 0.271407 | 0.010766 | 56.615 |
| `stratified_random_4096` | C04_OPS | 0.242612 | 0.244103 | 0.007155 | 0.233907 | 0.261750 | 0.009301 | 59.232 |
| `stratified_random_4096` | C05_FASTPATH | 0.185868 | 0.189761 | 0.009237 | 0.182389 | 0.218446 | 0.006993 | 45.378 |
| `stratified_random_4096` | C06_INLINE_ARITHMETIC | 0.125779 | 0.126859 | 0.004341 | 0.121029 | 0.139796 | 0.003334 | 30.708 |
- `stratified_random_4096` C05_FASTPATH vs C03: paired median -19.610%; mean -18.875%; 95% bootstrap CI [-21.230%, -18.261%].
- `stratified_random_4096` C06_INLINE_ARITHMETIC vs C03: paired median -46.034%; mean -45.798%; 95% bootstrap CI [-46.441%, -44.445%].
- `stratified_random_4096` C06_INLINE_ARITHMETIC vs C05_FASTPATH: paired median -32.505%; mean -33.037%; 95% bootstrap CI [-33.643%, -31.760%].

## Profiling and memory

| Candidate | Calls | Calls/input | Product helper calls | Store helper calls | Subtract helper calls | Median traced peak bytes |
|---|---:|---:|---:|---:|---:|---:|
| C03 | 83201 | 325.0 | 1280 | 4352 | 1024 | 8940 |
| C04_OPS | 81921 | 320.0 | 1280 | 4352 | 1024 | 9638 |
| C05_FASTPATH | 62465 | 244.0 | 1280 | 4352 | 1024 | 7408 |
| C06_INLINE_ARITHMETIC | 8705 | 34.0 | 0 | 0 | 0 | 4968 |

cProfile and tracemalloc include instrumentation effects and do not by themselves prove causation. Memory is traced Python allocation peak, not RSS.

## Test and validation execution

- Focused C06 tests: 20 passed, 0 failed.
- INVSQRT regression suite: 358 passed, 0 failed.
- Syntax validation: passed; `git diff --check`: passed.

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider tests/test_inline_arithmetic_candidate.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider tests/test_fixed_point.py tests/test_fixed_point_differential.py tests/test_precision_experiment.py tests/test_reduced_width_arithmetic.py tests/test_reduced_width_experiment.py tests/test_full_domain_validation.py tests/test_candidate_resource_audit.py tests/test_candidate_width_search.py tests/test_arithmetic_dag_analysis.py tests/test_candidate_performance_analysis.py tests/test_fastpath_candidate.py tests/test_inline_arithmetic_candidate.py
```

## Decision, limitations, and next step

**RETAIN C06_INLINE_ARITHMETIC.** Retention requires exhaustive stage/output/repeat/oracle correctness, a greater-than-2% median improvement over C05 with paired 95% intervals below -2% on both corpora, an improvement over C03 on both corpora, and no greater-than-10% traced-peak-memory regression versus C05.

All measurements are classical Python execution. No quantum gate, qubit, Toffoli/T, competition score, or verifier claim is made. C03 remains the reference; C06 is the leading experimental fast path for this local result, with C05 retained unchanged as the comparison baseline.

## Reproduction

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m invsqrt_opt.inline_arithmetic_candidate
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider tests/test_inline_arithmetic_candidate.py
```

## Input corpus SHA-256

| Corpus | Count | SHA-256 |
|---|---:|---|
| `p002_historical_387` | 387 | `f7abeef42f42802705041c229fa868d2929cdc2ff7f593c4f46ed89ab2d9e304` |
| `stratified_random_4096` | 4096 | `6d1c51c8278fc353629cbd950cfba289e84adc888d35e3abf21ba714bfdf251e` |

## Baseline and deliverable SHA-256

| Kind | Path | SHA-256 |
|---|---|---|
| Baseline | `docs/research/INVSQRT_004_FULL_DOMAIN_VALIDATION_REPORT.md` | `a683cc209758cf94d7751af844d5566375f121609fb82f758a5a6186108e31ab` |
| Baseline | `docs/research/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_REPORT.md` | `de29eb6e6acda4b63b4f71a902bd131d40bb3b01b0e8913adadf0475bf4989dd` |
| Baseline | `docs/research/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_REPORT.md` | `9c96707915fb4b85ca4d41672a8f6923042fe4e4ef95242748d2b789d49d13ee` |
| Baseline | `docs/research/INVSQRT_007_ARITHMETIC_DAG_OPTIMIZATION_REPORT.md` | `daa9ecd440cd1ef7d25212421f2d2f2abc95d380e01880bc7ebf6b18760d3bd2` |
| Baseline | `docs/research/INVSQRT_008_CANDIDATE_PERFORMANCE_REPORT.md` | `c63e5c8671c9a830edb5f937642f3c833dd7acd12489b6c087c924b4bb0e3d7c` |
| Baseline | `docs/research/INVSQRT_009_FASTPATH_OPTIMIZATION_REPORT.md` | `5cb1c2085f6e70551be0f4962aa83f6ce493c3f4319ee1db28d8a3e950efb7c2` |
| Baseline | `results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json` | `fab9258397026b826f065004ea9118f868057ccdde26a42f35ac383ebf6bc2c9` |
| Baseline | `results/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_RESULTS.json` | `abed4434c5502f26fa8b4518b8c2d95615201e338e844ec079f66e811c8e89dc` |
| Baseline | `results/INVSQRT_004_FULL_DOMAIN_VALIDATION_RESULTS.json` | `e044f70c0d7c5315aae51ff623fc162184deef533fd96c8cba00bc18d110031a` |
| Baseline | `results/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_RESULTS.json` | `e6e1553542e1bb6e3f819ea82c438d45679bd654a1e62ccdd08439f28cd1204a` |
| Baseline | `results/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_RESULTS.json` | `c85cdeef7c76400b14a90409c80f604cda2ddcd6a92027b323bcb43b6901f14c` |
| Baseline | `results/INVSQRT_007_ARITHMETIC_DAG_RESULTS.json` | `ba8cdc76c3f17f9a1b46fd8f24e443aaae977d1f90f46310c614c545731efbea` |
| Baseline | `results/INVSQRT_008_CANDIDATE_PERFORMANCE_RESULTS.json` | `38f3db087f4969305c4b870ca05781244e548470608f59be507c3a5ba848fd92` |
| Baseline | `results/INVSQRT_009_FASTPATH_RESULTS.json` | `409c28af3b28deadcb9c94f05531532cafdb71c68d3e6621d7d10d6699bbd4a6` |
| Baseline | `src/invsqrt_opt/arithmetic_dag_analysis.py` | `b2df8cde17614c89a713aeb2a880754c38ed30209bc56088ff2ad158a8173a38` |
| Baseline | `src/invsqrt_opt/candidate_performance_analysis.py` | `3326b3b6fe92de95e4768475319564410338bdb473a5a4c89bb54aa974fadd02` |
| Baseline | `src/invsqrt_opt/contract.py` | `89e4583d3ba2bd210db93cfc8af66a0609e6fb50ae9789c284c2d1bee904e52e` |
| Baseline | `src/invsqrt_opt/fastpath_candidate.py` | `ed5994a3c25fcf8ed781f8575ec5ef9eddf50c3a915b445f8659d71932a02245` |
| Baseline | `src/invsqrt_opt/fixed_point.py` | `f651488160143f8be71e8ac048ad55e64e4aa973fd859c2eca021e1a32ed6eb0` |
| Baseline | `src/invsqrt_opt/precision_experiment.py` | `9dcbd07eb1ce94e0e74f12b611abc18b9840fb2f838e9c4e78822ac32e6b8f16` |
| Baseline | `src/invsqrt_opt/reduced_width_arithmetic.py` | `2020324367fa2b0578559cb8c20d622a2b29acad2c6fc4da579410d83f459353` |
| Baseline | `src/invsqrt_opt/reference_math.py` | `0f803b0a7fbf11d2e4039e5dbc9e0f443dba3c2bf4c16512c9f2f4f94734a743` |
| Baseline | `tests/test_arithmetic_dag_analysis.py` | `b4f14fbfdc4bede7fcef3ed3bdcafdd2b845aa49e6d870a39d127d0588669862` |
| Baseline | `tests/test_candidate_performance_analysis.py` | `5a7d340d19d1c19ab7266685ff90c71b1efcd672742b486843bca97099da8aaf` |
| Baseline | `tests/test_fastpath_candidate.py` | `92ffd33260bc9dd10078a9376c1667c27ea6aad19fa26daf2b0cd312058e1262` |
| New/source | `src/invsqrt_opt/arithmetic_dag_analysis.py` | `b2df8cde17614c89a713aeb2a880754c38ed30209bc56088ff2ad158a8173a38` |
| New/source | `src/invsqrt_opt/candidate_performance_analysis.py` | `3326b3b6fe92de95e4768475319564410338bdb473a5a4c89bb54aa974fadd02` |
| New/source | `src/invsqrt_opt/contract.py` | `89e4583d3ba2bd210db93cfc8af66a0609e6fb50ae9789c284c2d1bee904e52e` |
| New/source | `src/invsqrt_opt/fastpath_candidate.py` | `ed5994a3c25fcf8ed781f8575ec5ef9eddf50c3a915b445f8659d71932a02245` |
| New/source | `src/invsqrt_opt/fixed_point.py` | `f651488160143f8be71e8ac048ad55e64e4aa973fd859c2eca021e1a32ed6eb0` |
| New/source | `src/invsqrt_opt/inline_arithmetic_candidate.py` | `1b8b50fc5f810f09540e28299654f0b21ad8f70656a7694b2298df11c6c5a4a7` |
| New/source | `src/invsqrt_opt/precision_experiment.py` | `9dcbd07eb1ce94e0e74f12b611abc18b9840fb2f838e9c4e78822ac32e6b8f16` |
| New/source | `src/invsqrt_opt/reduced_width_arithmetic.py` | `2020324367fa2b0578559cb8c20d622a2b29acad2c6fc4da579410d83f459353` |
| New/source | `src/invsqrt_opt/reference_math.py` | `0f803b0a7fbf11d2e4039e5dbc9e0f443dba3c2bf4c16512c9f2f4f94734a743` |
| New/source | `tests/test_inline_arithmetic_candidate.py` | `a55c25221ef3abc89736d313b429fefc069633cac3b864ed808c1ab4a37100f2` |
