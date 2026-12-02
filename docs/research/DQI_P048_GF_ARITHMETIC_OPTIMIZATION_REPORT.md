# DQI-P048 - GF(2^12) Arithmetic Optimization

## 1. Executive summary

P048 implements and validates an opt-in GF(2^12) logarithm-table arithmetic
candidate for the existing DQI polynomial-basis field.

The candidate is:

- Correct for all 4096 squares.
- Correct for all 4095 nonzero inverses.
- Correct for all 4096 x 4096 ordered multiplication pairs.
- Match-compatible with existing field validation and exception behavior.
- Faster for multiplication, squaring, inversion, dense syndrome construction,
  and the representative full-decoder workload measured in P048.
- Isolated in `src/dqi_decoder/field_optimized.py`; it does not replace the
  existing default field implementation.

Measured candidate speedups, based on 150 measured repetitions over five
interleaved batches, were:

| Operation/workload | Baseline median | Candidate median | Speedup |
|---|---:|---:|---:|
| 4096 multiplications | 4.594735 ms | 1.116573 ms | 4.115x |
| 256 squaring operations | 0.283930 ms | 0.084792 ms | 3.349x |
| 256 inversions | 6.359319 ms | 0.091960 ms | 69.153x |
| 4095-symbol dense syndrome | 301.263024 ms | 87.686215 ms | 3.436x |
| 4-pattern decoder batch | 6236.229092 ms | 5365.749099 ms | 1.162x |

The candidate is therefore reproducibly faster in this one-host experiment.
The exact full-decoder workload produced equal baseline/candidate results.
The recommendation is **A: Candidate is correct and demonstrates reproducible
classical performance improvement; ready for owner review and possible
integration**.

This is an owner-review gate, not authorization to change the default field
implementation or automatic dispatch.

## 2. Repository identity and Git state

| Item | State |
|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` |
| Branch | `feat/dqi-decoder` |
| HEAD | `39bc592b3c0c8bd12f704a0053a6e66629bdeb5a` |
| Latest commit | `feat(dqi): complete decoder integration and EEA assurance reports` |
| Staged changes | None |

Pre-existing tracked modifications and P034-B/P035/P041-P047 work remained
present and unmodified by P048.

## 3. Existing field implementation

The existing `src/dqi_decoder/field.py` uses polynomial-basis
`GF(2^12)`:

- Field degree: 12
- Field size: 4096
- Modulus: `0x1053`
- Polynomial basis bit `k`: coefficient of `alpha^k`
- Generator in repository conventions: `alpha = 2`
- Addition: XOR
- Multiplication: shift/XOR carryless multiplication with degree-12 reduction
- Squaring: no dedicated public primitive; multiplication with equal operands
- Inversion: `power(value, 4094)`
- Power: binary exponentiation using field multiplication

Public baseline APIs:

- `validate_element(value) -> int`
- `add(left, right) -> int`
- `multiply(left, right) -> int`
- `power(base, exponent) -> int`
- `inverse(value) -> int`

Baseline validation requires a built-in `int`, rejects booleans, rejects
values outside `0..4095`, rejects negative power exponents, and raises
`ValueError` for zero inversion.

The baseline implementation is unchanged.

## 4. Production call sites

Field operations are consumed by syndrome, polynomial, decoder, error
evaluator/magnitude/location, reversible primitive, reversible polynomial,
and reversible EEA modules.

The P048 candidate is not exported or inserted into these call paths. It is
available only by explicit opt-in import:

```python
from dqi_decoder import field_optimized
```

No automatic selection or default replacement is present.

## 5. Candidate algorithms

### C2-A: Log/antilog multiplication

The candidate stores:

- `_EXP[e] = alpha^e`, `0 <= e < 4095`
- `_LOG[v] = e` for nonzero `v`

Multiplication uses:

```text
left * right = EXP[(LOG[left] + LOG[right]) mod 4095]
```

This is an exact finite-field implementation under the same polynomial-basis
representation. Zero returns zero before table lookup.

### C2-B: Log/antilog squaring

Squaring uses:

```text
v^2 = EXP[(2 * LOG[v]) mod 4095]
```

Zero returns zero directly.

### C2-C: Log/antilog inversion

Inversion uses:

```text
v^-1 = EXP[(-LOG[v]) mod 4095]
```

Zero retains the baseline `ValueError("zero has no multiplicative inverse")`.

### C2-D: Lookup construction

The candidate table is initialized at import time using an independent
carryless-polynomial `alpha=2` table construction. Table construction was
not used as the benchmark oracle.

Measured table metadata:

| Item | Size |
|---|---:|
| EXP entries | 4095 |
| LOG entries | 4096 |
| EXP tuple | 32,808 bytes |
| LOG tuple | 32,816 bytes |
| Estimated element payload | 229,348 bytes |

This is a Python-object estimate, not process-RSS measurement. Cold module
import median was 117.732 ms for the candidate versus 107.710 ms for the
baseline module: an initialization cost of approximately 10.023 ms.

## 6. Correctness validation

The candidate test module validates:

- All 4096 squares against baseline multiplication.
- All 4095 nonzero inverses against baseline inversion.
- Independent carryless polynomial multiplication for all 4096 x 4096
  ordered multiplication pairs.
- Independent product-to-one property for every nonzero inverse.
- Zero and invalid-input behavior.
- Commutativity and multiplication identities.
- 4096 randomized baseline-vs-candidate multiplication comparisons.
- 4096 randomized baseline-vs-candidate power comparisons.

The exhaustive multiplication test executed 16,777,216 pairs.

The P048 focused regression command passed 55 tests:

- Candidate field tests
- Existing field tests
- Sparse syndrome tests
- Dense syndrome tests
- P033 differential tests
- Full decoder tests

The complete DQI unittest discovery passed 210 tests with no failures,
errors, or skips.

The P033 independent oracle uses the existing production contract and
carryless-polynomial arithmetic rather than candidate arithmetic.

## 7. Benchmark methodology

The benchmark ran five interleaved batches. Every batch used:

- 3 warm-up repetitions per method.
- 30 measured repetitions per method.
- 4096 deterministic multiplication pairs.
- 256 deterministic square and inverse values.
- 4095 deterministic dense syndrome symbols.
- Four decoder patterns at weights 1, 2, 17, and 35.
- `time.perf_counter_ns()`.
- A fixed workload seed `48048`.

Methods:

1. Baseline multiplication
2. Candidate multiplication
3. Baseline squaring using multiplication
4. Candidate squaring
5. Baseline inversion
6. Candidate inversion
7. Baseline dense syndrome
8. Candidate dense syndrome
9. Baseline representative decoder batch
10. Candidate representative decoder batch

The candidate decoder test patches candidate operations into the existing
decoder modules only for the measured candidate call and restores all module
globals afterward. No production file or default implementation is changed.

## 8. Raw performance results

All operation summaries contain 150 raw timing samples (5 batches x 30
repetitions). Candidate results are not based on a single timing sample.

| Method | Median | IQR | MAD | Minimum | Maximum |
|---|---:|---:|---:|---:|---:|
| Baseline multiply batch | 4.594735 ms | 575803 ns | 247486 ns | 4.233119 ms | 16.955904 ms |
| Candidate multiply batch | 1.116573 ms | 328258 ns | 175248 ns | 0.811302 ms | 2.551150 ms |
| Baseline square batch | 0.283930 ms | 26367 ns | 11106 ns | 0.259413 ms | 0.570004 ms |
| Candidate square batch | 0.084792 ms | 79649 ns | 39389 ns | 0.035477 ms | 0.258252 ms |
| Baseline inverse batch | 6.359319 ms | 638256 ns | 279331 ns | 5.907270 ms | 10.161989 ms |
| Candidate inverse batch | 0.091960 ms | 80446 ns | 41579 ns | 0.033784 ms | 0.230919 ms |
| Baseline dense syndrome | 301.263024 ms | 27892374 ns | 14229798 ns | 274.561786 ms | 437.381861 ms |
| Candidate dense syndrome | 87.686215 ms | 10259480 ns | 5369894 ns | 78.492712 ms | 146.625449 ms |
| Baseline decoder batch | 6236.229092 ms | 587389692 ns | 321923218 ns | 5661.959888 ms | 8252.754015 ms |
| Candidate decoder batch | 5365.749099 ms | 563799194 ns | 295306051 ns | 4830.382093 ms | 7281.684560 ms |

Candidate speedups:

| Candidate | Speedup |
|---|---:|
| Multiplication | 4.115x |
| Squaring | 3.349x |
| Inversion | 69.153x |
| Dense syndrome | 3.436x |
| Representative decoder batch | 1.162x |

Per-batch multiply medians:

| Batch | Baseline multiply | Candidate multiply |
|---:|---:|---:|
| 1 | 4.417944 ms | 1.095738 ms |
| 2 | 4.443292 ms | 1.113532 ms |
| 3 | 4.434370 ms | 1.130715 ms |
| 4 | 4.421957 ms | 1.097527 ms |
| 5 | 4.451383 ms | 1.024934 ms |

Per-batch dense-syndrome medians:

| Batch | Baseline | Candidate |
|---:|---:|---:|
| 1 | 285.721182 ms | 80.670849 ms |
| 2 | 286.089238 ms | 81.329888 ms |
| 3 | 285.044733 ms | 81.206693 ms |
| 4 | 285.573408 ms | 80.944867 ms |
| 5 | 285.535080 ms | 81.197473 ms |

All five batches favored the candidate for multiplication and syndrome
construction.

## 9. End-to-end DQI impact

P048 measured candidate usage in the full decoder modules for patterns at
weights 1, 2, 17, and 35. Baseline and candidate produced exactly equal
`FullDecodeResult` structures for all four patterns.

The representative decoder batch showed a 16.2% median runtime improvement.
This is a measured end-to-end effect for a finite workload, not a universal
decoder guarantee.

## 10. Memory and initialization

The candidate tables add approximately 229 KB of estimated Python element
payload plus tuple overhead, according to `sys.getsizeof` values.

Cold import medians over 30 subprocess imports:

| Implementation | Median |
|---|---:|
| Baseline field | 107.710 ms |
| Candidate field | 117.732 ms |

The cold candidate import was slower by approximately 10.023 ms. This cost is
amortized after module import but may matter to short-lived processes.

No process RSS or peak Python allocation tracker was used. Memory conclusions
are limited to table-object size estimates.

## 11. Limitations

- The benchmark ran on one WSL2 host.
- It does not establish cross-host portability or cross-machine speedups.
- The decoder workload is representative, not exhaustive.
- Candidate-table initialization is measured in process-start overhead, not
  in every warmed operation.
- The report does not claim official verifier compatibility or quantum
  resource improvements.
- The candidate module is opt-in and is not integrated with production call
  sites.

## 12. Candidate risks

The principal correctness risks are table completeness and primitive
generation. Both are checked exhaustively and against baseline multiplication.

Invalid-input behavior is preserved for tested types and ranges. The candidate
adds no coercion or silent truncation. It preserves the existing polynomial
basis and modulus.

Potential integration risks are dependency on import-time table setup,
additional memory, and keeping two implementations synchronized when field
constants or semantics change.

## 13. Final recommendation

**A. Candidate is correct and demonstrates reproducible classical
performance improvement; ready for owner review and possible integration.**

The candidate should remain opt-in until owner review approves integration.
No default field behavior or automatic dispatch should be changed by P048.

## 14. Artifact SHA-256 manifest

| Artifact | SHA-256 |
|---|---|
| Candidate implementation | `78b4bdbbaf5a5a5aac73dd57043120337f904f10b89b9cd641cf4899e339f48e` |
| Candidate tests | `62388d618c43315525dbb3bfbdbac39db5b49d3cff323d75a6c558a48708d4a0` |
| P048 benchmark harness | `0081d74d9c425fa2412d4edfa5a4e51eaf7f213942071ff14e054d33d1e73d63` |
| P048 raw results | `621804efd1dda20a5ce725f422a170778840fb99472ab96404933f92292968aa` |
