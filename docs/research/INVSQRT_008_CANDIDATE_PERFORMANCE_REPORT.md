# INVSQRT-008 — Candidate Performance Analysis

**Decision: REJECT.**

C04_OPS is slower on both input sets, including the historical 387 corpus, with the 95% bootstrap intervals above zero; saved Python operations do not justify retaining this runtime regression.

## Preflight

- Repository root: `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI`.
- Branch: `feat/invsqrt-optimization`.
- HEAD: `44f81ae566c71b5353ef98dcd0a0a31dd4613d55`.
- Upstream status at preflight: `origin/feat/invsqrt-optimization`, 0 ahead / 0 behind.
- Staged and tracked-modified paths at preflight: none.
- Required INVSQRT-007 hashes and its referenced INVSQRT-006/earlier sources/results were verified before benchmark execution.

## Benchmark design and environment

- Python: `3.14.4` (CPython).
- Platform: `Linux-6.18.33.2-microsoft-standard-WSL2-x86_64-with-glibc2.43`; CPU: `AMD Ryzen 5 5500H with Radeon Graphics`.
- Logical CPUs: 8; process affinity CPUs: 8.
- GC enabled: True; Python hash seed: `random/default`.
- Seed: `20261204`. Warmups: 3 complete passes per candidate; measured repetitions: 30 per candidate.
- The same ordered inputs are used for C03 and C04_OPS; candidate order alternates each repetition. All measured checksums matched.
- Timer: `perf_counter` around evaluator calls only; candidate-name dispatch is resolved outside the timed interval. Each trial runs in the same process, with no candidate-specific warm/cold start.

| Input set | Count | SHA-256 | Endpoints | All normalization boundaries |
|---|---:|---|---|---|
| `p002_historical_387` | 387 | `c382b32cd6e61886ecb949ce3ddfdf497ccc1e173414e6843ce0d87664e3619a` | True | True |
| `stratified_random_4096` | 4096 | `3fa4808ab86856dfa7951f475c4e0df7e6cc7139dfaf0f1ca34d2af010309ca2` | True | True |

The 387-input set is the exact INVSQRT-002 corpus. The larger set is seeded, unique, and includes domain endpoints plus powers-of-two and normalization-boundary neighbors.

## Timing results

Times are Python evaluator wall time. Relative differences are paired per-repetition values; positive means C04_OPS is slower.

| Input set | Candidate | Median s | Mean s | Std dev s | Min s | Max s | IQR s | Median µs/input |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `p002_historical_387` | C03 | 0.021538 | 0.021905 | 0.001160 | 0.020664 | 0.025180 | 0.001301 | 55.655 |
| `p002_historical_387` | C04_OPS | 0.022626 | 0.023113 | 0.001388 | 0.021692 | 0.027468 | 0.002030 | 58.464 |

**p002_historical_387 paired C04_OPS−C03:** median +5.214%, mean +5.630%; bootstrap 95% CI [+4.300%, +6.185%].

<details><summary>Raw timings by repetition (seconds)</summary>

- C03: `[0.021662901001036516, 0.021473986000273726, 0.022511070999826188, 0.020868360001259134, 0.02075701899957494, 0.02121075099967129, 0.020664242998464033, 0.02098830800059659, 0.02119998200032569, 0.02080449799905182, 0.021015419999457663, 0.02208831099960662, 0.021054363000075682, 0.022267791000558645, 0.021127484000317054, 0.021130167000592337, 0.02111182299995562, 0.021602978000373696, 0.021334776998628513, 0.023549289000584395, 0.02206635800030199, 0.022191926998857525, 0.022384363999663037, 0.022325271000227076, 0.025180340999213513, 0.022547432999999728, 0.023091248000127962, 0.02509142700000666, 0.02281259799929103, 0.02104008700007398]`
- C04_OPS: `[0.02290882099987357, 0.02277228200000536, 0.024271591999422526, 0.02234096599931945, 0.02182314600031532, 0.02207396399899153, 0.022661541001070873, 0.02207806200021878, 0.02169242700074392, 0.02194675200007623, 0.022031321999747888, 0.02204717299900949, 0.02258969400099886, 0.02211932899990643, 0.02214542900037486, 0.02224300600028073, 0.022064666000005673, 0.02182287499999802, 0.02746762700007821, 0.024375621000217507, 0.02412774000003992, 0.023353647000476485, 0.024292452999361558, 0.026059554000312346, 0.0236023910001677, 0.02419919500061951, 0.024035103000642266, 0.025040085000000545, 0.02284031099952699, 0.022370878999936394]`

</details>

| `stratified_random_4096` | C03 | 0.225800 | 0.226323 | 0.005629 | 0.218068 | 0.237032 | 0.007968 | 55.127 |
| `stratified_random_4096` | C04_OPS | 0.236319 | 0.241709 | 0.024303 | 0.229185 | 0.366569 | 0.005412 | 57.695 |

**stratified_random_4096 paired C04_OPS−C03:** median +4.819%, mean +6.836%; bootstrap 95% CI [+4.055%, +6.000%].

<details><summary>Raw timings by repetition (seconds)</summary>

- C03: `[0.23318551900047169, 0.21909565700116218, 0.22763050899993686, 0.21958282199921086, 0.22990651200052525, 0.22567627700118464, 0.22117407500081754, 0.23245582100025786, 0.22955563499999698, 0.22095076900041022, 0.22703726600047958, 0.22399316600058228, 0.2275051649994566, 0.22279045899995253, 0.2277463890004583, 0.21898435000002792, 0.22439061799923365, 0.22236719400098082, 0.22167892499965092, 0.22460640300050727, 0.23142163999909826, 0.23638708499856875, 0.2345267460004834, 0.23703162699894165, 0.22557985099956568, 0.23598397900059354, 0.22592325899859134, 0.21829056199931074, 0.21806847900006687, 0.22616614599974127]`
- C04_OPS: `[0.23985243000061018, 0.23905210200064175, 0.2410599459999503, 0.2377417299994704, 0.24127937499906693, 0.23676584900022135, 0.2345533810002962, 0.23315217599883908, 0.247125801999573, 0.23056894299952546, 0.23600180599896703, 0.23457557300025655, 0.3665692399990803, 0.2363112330003787, 0.23287924299984297, 0.22918484100046044, 0.2399597290004749, 0.24590214999989257, 0.2309563499984506, 0.2379733950001537, 0.23632596199968248, 0.23501956799918844, 0.242552951000107, 0.23599714800002403, 0.2583725990007224, 0.23947625099935976, 0.23195050100002845, 0.23450973900071403, 0.2300174159991002, 0.23557649800022773]`

</details>

The INVSQRT-007 run reported a 387-input median of 0.021544 s (C03) versus 0.022777 s (C04_OPS), or +5.72% C04 latency. The paired 30-repetition measurements above test whether that single-run observation reproduces.

## Profiling and cost attribution

### Direct observations

| Candidate | Calls profiled | `_bit` calls | Top cumulative functions |
|---|---:|---:|---|
| C03 | 82945 | 14080 | reduced_width_arithmetic.py:206:evaluate_reduced_width; reduced_width_arithmetic.py:129:truncated_product; ~:0:<built-in method builtins.isinstance>; ~:0:<method 'extend' of 'list' objects> |
| C04_OPS | 81665 | 0 | arithmetic_dag_analysis.py:150:evaluate_c04_ops; reduced_width_arithmetic.py:129:truncated_product; <string>:2:__init__; fixed_point.py:69:__post_init__ |

### Isolated normalized-bit extraction kernel

This microbenchmark compares the C03 38 helper reads at selector, delta, and product-row sites against C04's 22-bit tuple construction and indexed reads. It is not end-to-end evaluator timing.

| Kernel | Reads per normalized value | Median s | Mean s | Std dev s | IQR s |
|---|---:|---:|---:|---:|---:|
| C03_repeated_helper_reads | 38 | 0.001217 | 0.001311 | 0.000187 | 0.000289 |
| C04_tuple_cache_reads | 22 | 0.001201 | 0.001271 | 0.000199 | 0.000123 |

C04's cached 22-bit tuple shallow size: 224 bytes (tuple references only; shared 0/1 integer objects excluded).
Paired microkernel median C04−C03: -5.377%; bootstrap 95% CI [-10.391%, +2.847%].

The profiler includes its own overhead; these function-call/timing figures are attribution evidence, not the benchmark timing.

### Memory observations

| Candidate | Median per-call peak traced bytes | Mean peak bytes | Peak IQR bytes |
|---|---:|---:|---:|
| C03 | 8940 | 8940.9 | 0.0 |
| C04_OPS | 9638 | 9638.9 | 0.0 |

tracemalloc peak during one evaluator call after gc.collect; Python allocations only, not process RSS or total allocator arena.
Median traced peak difference C04−C03: +698 bytes (+7.81%).

### Cost interpretation

Measured: complete-call timings, cProfile call/time summaries, and tracemalloc per-call peaks. Inferred, not causally isolated: C04's per-call candidate/precision setup and temporary mappings are plausible overhead sources: these constructions are visible in C04 source and not equivalently repeated in C03. The extraction-only microbenchmark was not statistically conclusive, so the bit-cache itself is not a demonstrated cause. The profiler and allocator measurements do not quantify production RSS or independently prove any cause.

## Correctness evidence

No correctness source was changed, so the complete sweep was not rerun. The verified INVSQRT-007 artifact records 3,133,452/3,133,452 inputs, zero intermediate/output mismatches, zero arithmetic failures, zero precision violations, and maximum relative error `2.842614708013941614117521216687986806611850406336682228951484899913194E-8` against the `2^-24` threshold (`5.9604644775390625E-8`).

## Performance decision

**REJECT C04_OPS.** C04_OPS is slower on both input sets, including the historical 387 corpus, with the 95% bootstrap intervals above zero; saved Python operations do not justify retaining this runtime regression.

The C04 bit-extraction reduction is a Python-level operation-count change only. This experiment makes no claim about qubits, Toffoli/T cost, reversible depth, quantum runtime, score, or verifier acceptance.

## Reproduction and limitations

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m invsqrt_opt.candidate_performance_analysis --seed 20261204 --large-size 4096 --repetitions 30 --warmups 3
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider tests/test_candidate_performance_analysis.py
```

The focused performance tests and INVSQRT regression suite passed 319 tests total in the recorded run; 0 failures and 0 skips.

Regression command:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider tests/test_fixed_point.py tests/test_fixed_point_differential.py tests/test_precision_experiment.py tests/test_reduced_width_arithmetic.py tests/test_reduced_width_experiment.py tests/test_full_domain_validation.py tests/test_candidate_resource_audit.py tests/test_candidate_width_search.py tests/test_arithmetic_dag_analysis.py tests/test_candidate_performance_analysis.py
```


The benchmark uses two deterministic sets and 30 repetitions; it is still a local Python microbenchmark and can be affected by shared-host load, interpreter specialization, and platform-specific allocator behavior.
The larger set uses unique pseudo-random points plus all generated boundary witnesses. Future work: if bit reuse is still desired, prototype a lower-allocation representation in a separate candidate and benchmark it against this fixed C03 reference; do not infer circuit-level benefit.

## Source and input artifact SHA-256

| Kind | Path or label | SHA-256 |
|---|---|---|
| Source | `arithmetic_dag_analysis.py` | `b2df8cde17614c89a713aeb2a880754c38ed30209bc56088ff2ad158a8173a38` |
| Source | `c01_range_audit.py` | `89b27ddb4b5a370a5ba947f1d5c0f551349e64f18ccdfcd51cdc2a958fffdf4b` |
| Source | `candidate_resource_audit.py` | `291a4a35c4da4b66afc95b8e1be578c30131b31680c3e43fd177d63b716f3fc9` |
| Source | `candidate_width_search.py` | `78440cc366ff5935897136e3d8abfd4838b11416b4290ee2931aff1db7317150` |
| Source | `contract.py` | `89e4583d3ba2bd210db93cfc8af66a0609e6fb50ae9789c284c2d1bee904e52e` |
| Source | `fixed_point.py` | `f651488160143f8be71e8ac048ad55e64e4aa973fd859c2eca021e1a32ed6eb0` |
| Source | `full_domain_validation.py` | `616d731b003a6559cd7bddba6b27806f38253f968a2484df13b358022e9500ec` |
| Source | `precision_experiment.py` | `9dcbd07eb1ce94e0e74f12b611abc18b9840fb2f838e9c4e78822ac32e6b8f16` |
| Source | `reduced_width_arithmetic.py` | `2020324367fa2b0578559cb8c20d622a2b29acad2c6fc4da579410d83f459353` |
| Source | `reduced_width_experiment.py` | `6b38530d3f7377364bdcad6e3ae915d315bb12e45c0b490fcd0eef1b0b1f4ee5` |
| Source | `reference_math.py` | `0f803b0a7fbf11d2e4039e5dbc9e0f443dba3c2bf4c16512c9f2f4f94734a743` |
| Source | `register_width_analysis.py` | `40f1cd0924778562182562f6a69dc69463783677627c50a59fbb3dbdfdb5dbfb` |
| Source | `src/invsqrt_opt/candidate_performance_analysis.py` | `3326b3b6fe92de95e4768475319564410338bdb473a5a4c89bb54aa974fadd02` |
| Source | `test_arithmetic_dag_analysis.py` | `b4f14fbfdc4bede7fcef3ed3bdcafdd2b845aa49e6d870a39d127d0588669862` |
| Source | `tests/test_candidate_performance_analysis.py` | `5a7d340d19d1c19ab7266685ff90c71b1efcd672742b486843bca97099da8aaf` |
| Input artifact | `docs/research/INVSQRT_004_FULL_DOMAIN_VALIDATION_REPORT.md` | `a683cc209758cf94d7751af844d5566375f121609fb82f758a5a6186108e31ab` |
| Input artifact | `docs/research/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_REPORT.md` | `de29eb6e6acda4b63b4f71a902bd131d40bb3b01b0e8913adadf0475bf4989dd` |
| Input artifact | `docs/research/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_REPORT.md` | `9c96707915fb4b85ca4d41672a8f6923042fe4e4ef95242748d2b789d49d13ee` |
| Input artifact | `docs/research/INVSQRT_007_ARITHMETIC_DAG_OPTIMIZATION_REPORT.md` | `daa9ecd440cd1ef7d25212421f2d2f2abc95d380e01880bc7ebf6b18760d3bd2` |
| Input artifact | `results/INVSQRT_002_FIXED_POINT_WIDTH_RESULTS.json` | `fab9258397026b826f065004ea9118f868057ccdde26a42f35ac383ebf6bc2c9` |
| Input artifact | `results/INVSQRT_003_REDUCED_WIDTH_ARITHMETIC_RESULTS.json` | `abed4434c5502f26fa8b4518b8c2d95615201e338e844ec079f66e811c8e89dc` |
| Input artifact | `results/INVSQRT_004_FULL_DOMAIN_VALIDATION_RESULTS.json` | `e044f70c0d7c5315aae51ff623fc162184deef533fd96c8cba00bc18d110031a` |
| Input artifact | `results/INVSQRT_005_CANDIDATE_RESOURCE_AUDIT_RESULTS.json` | `e6e1553542e1bb6e3f819ea82c438d45679bd654a1e62ccdd08439f28cd1204a` |
| Input artifact | `results/INVSQRT_006_CANDIDATE_WIDTH_SEARCH_RESULTS.json` | `c85cdeef7c76400b14a90409c80f604cda2ddcd6a92027b323bcb43b6901f14c` |
| Input artifact | `results/INVSQRT_007_ARITHMETIC_DAG_RESULTS.json` | `ba8cdc76c3f17f9a1b46fd8f24e443aaae977d1f90f46310c614c545731efbea` |
