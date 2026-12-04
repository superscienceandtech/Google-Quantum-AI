# INVSQRT-007 — Arithmetic DAG Optimization

**Disposition: CANDIDATE_FOUND_AND_VALIDATED.**

C04_OPS reuses normalized input bit extractions. It preserves the
existing arithmetic graph after bit decoding. Full-domain results
below determine whether correctness validation passed.

## Preflight

- Repository: `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI`.
- Branch: `feat/invsqrt-optimization`.
- HEAD: `44f81ae566c71b5353ef98dcd0a0a31dd4613d55`.
- INVSQRT-006 deliverables and INVSQRT-004/005/006 source/result
  hashes matched before edits. DQI, caches, and prior artifacts were preserved.

## C03 arithmetic DAG

Input normalization feeds bit decoding and the four-way coefficient
selector. The coefficient row and delta-bit controls feed three
row-truncated Horner products/subtractions. The final Horner value feeds
the bitwise square and Newton-result product; normalized bits and the
square feed the mantissa product. The correction `(3 << 28) - product`
and final product feed the Newton-result rows. The result is shifted
by `shift_pairs` to form the 40-bit phase numerator.

All multiplication rows apply the source-defined shifts before
accumulation; right shifts discard low bits. Coefficients are cached
from the unchanged table. No operation order, coefficient, scale,
rounding, truncation, or width changes in C04_OPS.

### Stage contracts

| Stage | Inputs → outputs | Arithmetic, widths, and truncation |
|---|---|---|
| `normalize` | `x, shift_pairs` → `normalized` | shift_pairs=(22-x.bit_length())//2; normalized=x<<(2*shift_pairs); register bits: `22`; exact checked unsigned left shift; no rounding Reuse: `selector, delta, mantissa_product` |
| `decode_and_select` | `normalized` → `top, second, third, interval_case` | extract bits 21, 20, 19; interval_case=third if top==0 else 2+second; register bits: `null`; bit extraction; no numeric rounding Reuse: `coefficient_lookup, delta` |
| `coefficient_lookup_and_delta` | `interval_case, normalized, top, third` → `c0..c3, delta_terms` | four cached coefficients rounded from source binary64 values at 17 fractional bits; delta has 14 control/weight terms; register bits: `17`; coefficient generation uses Python round (ties-to-even); fixed-point value stored unsigned Reuse: `horner` |
| `horner` | `c0..c3, delta_terms` → `r1, r2, r3` | three products of 14 gated rows followed by c2-product, c1-product, c0-product; register bits: `{"c03_selected_widths": {"horner_r1": 16, "horner_r2": 16}, "default_precision": 17}`; each row is shifted before accumulation; right shift discards low bits; no rounding; unsigned subtraction rejects underflow Reuse: `square, newton_result` |
| `square` | `r3 bit positions 1..17` → `square` | diagonal bit terms and pairwise bitwise-AND cross terms, shifted and accumulated; register bits: `28`; terms outside the 28-bit square position are omitted by the source condition; no rounding Reuse: `mantissa_product` |
| `mantissa_product` | `normalized bits 0..21, square` → `product` | 22 gated row contributions with row weight i-20; register bits: `{"c03_selected_width": 29, "source_default_capacity": 30}`; row shifts precede accumulation; right shifts discard low bits; C03 checked register capacity; no rounding Reuse: `newton_correction` |
| `newton_correction` | `product` → `correction` | (3 << 28) - product; register bits: `30`; exact checked unsigned subtraction; no rounding Reuse: `newton_result` |
| `newton_result_and_denormalize` | `r3 bits 1..17, correction, shift_pairs` → `result, phase_numerator` | 17 gated product rows; shift result left by shift_pairs; register bits: `{"phase_numerator": 40, "result_accumulator_capacity": 30}`; row-wise shifts discard low bits where shifted right; no rounding; checked final unsigned store Reuse: `none` |

C03 selected narrowed widths: `{"coefficient_c1": 16, "coefficient_c2": 16, "coefficient_c3": 15, "horner_r1": 16, "horner_r2": 16, "mantissa_product": 29}`.

### Optimization search disposition

- **Common-subexpression elimination:** found and implemented for the
  normalized-input selector, delta, and product-row bit reads.
- **Intermediate reuse:** exactly 16 normalized-bit values are reused;
  the 22 product-row bits are still each decoded once. The 17 Horner
  output bits are unchanged.
- **Constant multiplication:** the only counted constant multiplication
  in the data path is `2 * shift_pairs` for normalization. Rewriting it
  as a shift would substitute one scalar operator for another and does
  not reduce the number of arithmetic operations.
- **Shift-add / algebraic rewrite / reordering:** no safe reduction was
  established. Product rows already encode the fixed-point shifts, and
  changing their order or grouping risks changing per-row truncation.
- **Temporary elimination:** no additional temporary removal was shown
  to reduce arithmetic operations; loop/index and allocation costs are
  outside the stated operation-count scope.

## Candidate: C04_OPS

| Metric per input | C03 | C04_OPS | Change |
|---|---:|---:|---:|
| Python boolean-gating multiplication operators | 81 | 81 | 0 |
| Total counted multiplication operators | 82 | 82 | 0 |
| Addition/subtraction operators | 229 | 229 | 0 |
| Shift operators | 283 | 267 | -16 |
| Bitwise extraction masks | 55 | 39 | -16 |
| Constant multiplications | 1 | 1 | 0 |
| Reused normalized-bit expressions | 0 | 16 | +16 |

The 16 eliminated repeated normalized-bit extractions each removed
one shift and one mask. This is a Python-level operation inventory;
it is not a count of reversible arithmetic gates.

### Correctness

- Full domain: `1..3,133,452`; **3,133,452 inputs**.
- Candidate pairs: 3,133,452. Arithmetic failures: 0; overflow/underflow: 0/0.
- Intermediate stage mismatches: 0; output mismatches: 0.
- Precision violations: 0; max relative phase error `2.842614708013941614117521216687986806611850406336682228951484899913194E-8` at input `2588411`.
- Contract limit: `5.9604644775390625E-8`; remaining margin `3.117849769525120885882478783E-8`.
- Max absolute phase error: `1.676380634307861328125E-8` turns at input `1`.

This is exhaustive computational testing of the finite input domain,
not a formal proof or official verifier result.

### Runtime experiment

- Environment: CPython 3.14.4; Linux-6.18.33.2-microsoft-standard-WSL2-x86_64-with-glibc2.43; logical CPUs: 8.
- NumPy: 2.3.5; pytest: 9.0.2; processor: None.
- Corpus: INVSQRT-002 deterministic 387-input corpus; 387 identical inputs.
- Warm-up: 1 input(s) per candidate before timing; warmups excluded. Repetitions: 9; candidate order alternated.
- Timer: `perf_counter`; timing excludes oracle, validation, and report generation.

| Candidate | Raw seconds per repetition | Median seconds | Range (dispersion) | Median inputs/s |
|---|---|---:|---:|---:|
| C03 | `[0.02121074, 0.021544174, 0.021976045, 0.021882247, 0.022638331, 0.021429326, 0.021620701, 0.021261668, 0.021218716]` | 0.021544 | 0.001428 | 17963.1 |
| C04_OPS | `[0.022978223, 0.022838506, 0.022930592, 0.022774524, 0.022218557, 0.022525231, 0.022777339, 0.022674945, 0.024860592]` | 0.022777 | 0.002642 | 16990.6 |

Median runtime ratio C04_OPS/C03: **1.0572** (+5.72%). This is a small
classical corpus microbenchmark and does not imply a quantum runtime
change.

## Limitations and resource interpretation

C04_OPS preserves exact scalar-model values by memoizing pure bit
extractions. It may add tuple allocation/indexing overhead, which
can outweigh the removed Python shifts/masks; measurements are
reported rather than assumed. The arithmetic dependency chain is
unchanged.

A reversible circuit might share decoded controls, but fanout,
copying, uncomputation, ancilla liveness, and circuit topology may
erase or reverse any benefit. No gate-level implementation,
Toffoli/T count, qubit count, official verifier, or score result is
available or claimed.

## Reproduction

Regression tests were run with:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider tests/test_fixed_point.py tests/test_fixed_point_differential.py tests/test_precision_experiment.py tests/test_reduced_width_arithmetic.py tests/test_reduced_width_experiment.py tests/test_full_domain_validation.py tests/test_candidate_resource_audit.py tests/test_candidate_width_search.py tests/test_arithmetic_dag_analysis.py
```

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m invsqrt_opt.arithmetic_dag_analysis
```

Result JSON contains raw timing measurements, source/input hashes,
the operation inventory, and aggregate validation evidence. Report
rendering from that JSON is deterministic.

## Source and input artifact SHA-256

| Kind | Path | SHA-256 |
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
| Source | `test_arithmetic_dag_analysis.py` | `b4f14fbfdc4bede7fcef3ed3bdcafdd2b845aa49e6d870a39d127d0588669862` |
| Input artifact | `INVSQRT_002 results` | `fab9258397026b826f065004ea9118f868057ccdde26a42f35ac383ebf6bc2c9` |
| Input artifact | `INVSQRT_003 results` | `abed4434c5502f26fa8b4518b8c2d95615201e338e844ec079f66e811c8e89dc` |
| Input artifact | `INVSQRT_004 report` | `a683cc209758cf94d7751af844d5566375f121609fb82f758a5a6186108e31ab` |
| Input artifact | `INVSQRT_004 results` | `e044f70c0d7c5315aae51ff623fc162184deef533fd96c8cba00bc18d110031a` |
| Input artifact | `INVSQRT_005 report` | `de29eb6e6acda4b63b4f71a902bd131d40bb3b01b0e8913adadf0475bf4989dd` |
| Input artifact | `INVSQRT_005 results` | `e6e1553542e1bb6e3f819ea82c438d45679bd654a1e62ccdd08439f28cd1204a` |
| Input artifact | `INVSQRT_006 report` | `9c96707915fb4b85ca4d41672a8f6923042fe4e4ef95242748d2b789d49d13ee` |
| Input artifact | `INVSQRT_006 results` | `c85cdeef7c76400b14a90409c80f604cda2ddcd6a92027b323bcb43b6901f14c` |
