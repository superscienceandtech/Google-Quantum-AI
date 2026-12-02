# DQI-P049 — Independent GF(2^12) Arithmetic Optimization Audit

## 1. Executive Summary

**Final disposition: B — REQUIRES ADDITIONAL EVIDENCE**

The P048 log/antilog candidate is mathematically consistent with the baseline
GF(2^12) representation and modulus. Independent polynomial checks verified
that `0x1053` is irreducible over GF(2), that `alpha = 2` has multiplicative
order 4095, and that the candidate's tables contain every nonzero field
element exactly once. The existing candidate tests passed, including finite
domain comparisons over every multiplication pair, square, and nonzero
inverse. A separate deterministic dense-syndrome comparison and a
fully-candidate-patched comparison of the four recorded decoder inputs also
matched the baseline outputs.

The raw timing data independently reproduces all five reported warm-operation
speedups: multiplication 4.115x, squaring 3.349x, inversion 69.153x, dense
syndrome 3.436x, and the measured decoder batch 1.162x. These are one-host
classical measurements, not quantum-resource or competition-score evidence.

Two material evidence issues prevent treating the decoder result or all
reported initialization figures as fully verified:

1. The P048 decoder benchmark does not patch
   `dqi_decoder.reversible_primitives`, which supplies arithmetic to important
   reversible EEA/polynomial operations used by `decode_syndrome`. Its
   candidate decoder timing therefore is not a measurement of the complete
   decoder using candidate arithmetic.
2. The P048 report's cold-import medians (107.710 ms baseline and 117.732 ms
   candidate) do not match the corresponding raw JSON medians (114.748 ms and
   125.874 ms). The raw data still shows a candidate-import penalty, but the
   report's exact values are not supported by that raw artifact.

The candidate remains correct by the checks performed here and remains
appropriately opt-in. Before considering integration, the decoder experiment
and cold-start/memory evidence should be corrected and independently reviewed.

## 2. Repository State and Audit Scope

### Repository state

| Item | Observed state |
|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` |
| Branch | `feat/dqi-decoder` |
| HEAD | `1596709a2d05938ac15e180d39649d5c70f153d7` |
| Latest commit | `feat(dqi): add sparse syndrome and GF arithmetic optimizations` |
| Staged changes at audit start | None |
| Tracked unstaged changes at audit start | None |
| Pre-existing untracked paths at audit start | `benchmarks/dqi_decoder/__pycache__/`, `src/dqi_decoder/__pycache__/`, `src/invsqrt_opt/`, `tests/__pycache__/`, `tests/dqi_decoder/__pycache__/` |

The P048 raw artifact records an earlier HEAD, `39bc592b3c0c8bd12f704a0053a6e66629bdeb5a`.
Its source and benchmark SHA-256 metadata match the files audited in this
checkout, but the benchmark's Git revision metadata is historical.

### Scope and method

Inspected the baseline and candidate field modules, candidate tests, P048
benchmark harness, P048 raw JSON and report, the dense syndrome and full
decoder paths, and field-operation imports in DQI modules. Ran the focused
tests without bytecode or pytest-cache writes. Independently checked
polynomial irreducibility, generator order, table coverage, raw timing
summaries, one dense syndrome, and the saved decoder inputs.

This was a read-only audit apart from creating this report. The P048 harness
was not rerun: its decoder workload takes several seconds per sample and a
full 150-sample comparison would be lengthy; raw values were instead
recomputed directly from the saved samples. No production code, tests,
benchmark code, or raw benchmark data was changed.

### Audited source/API inventory

- `src/dqi_decoder/field.py` — baseline implementation.
- `src/dqi_decoder/field_optimized.py` — isolated log/antilog candidate.
- `tests/dqi_decoder/test_field_optimized.py` — candidate correctness tests.
- `benchmarks/dqi_decoder/benchmark_p048_gf_arithmetic.py` — timing harness.
- `benchmarks/dqi_decoder/results/P048_RAW_RESULTS.json` — raw timings and metadata.
- `docs/research/DQI_P048_GF_ARITHMETIC_OPTIMIZATION_REPORT.md` — P048 conclusions.
- `src/dqi_decoder/syndrome.py`, `src/dqi_decoder/full_decoder.py`, and DQI
  modules importing field operations — arithmetic consumers and benchmark path.

**Status: VERIFIED** for the repository identity and clean tracked/index state
at audit start. **Status: VERIFIED** that the listed pre-existing untracked
paths were preserved.

## 3. Mathematical Correctness Findings

### Representation, field, and API

Both modules use polynomial-basis integers with bit `k` denoting the
coefficient of `alpha^k`, for `0 <= k < 12`. Both define:

- Degree 12 and field size 4096.
- Modulus `0x1053`, representing
  `alpha^12 + alpha^6 + alpha^4 + alpha + 1`.
- Addition as validated bitwise XOR. In characteristic two, subtraction is
  the same operation; neither module exposes a separate subtraction API.
- Built-in `int` validation that rejects `bool`, non-integers, and values
  outside `0..4095`.
- `ValueError` for inverse of zero and for negative exponents; `TypeError` for
  non-integer exponents.

The common public signatures are:

```text
validate_element(value: object) -> int
add(left: int, right: int) -> int
multiply(left: int, right: int) -> int
power(base: int, exponent: int) -> int
inverse(value: int) -> int
```

The candidate additionally exposes `square(value: int) -> int`. These
operations are source-compatible in name and intended behavior. The candidate
does not transparently replace the baseline module: consumers import from
`field.py`, and no default integration or automatic selection is present.

### Independent modulus and generator checks

An independent GF(2) polynomial implementation applied the Rabin
irreducibility criterion. It found:

- `x^(2^12) mod 0x1053 = x`.
- `gcd(x^(2^6) - x, 0x1053) = 1`.
- `gcd(x^(2^4) - x, 0x1053) = 1`.

These establish irreducibility for this degree-12 polynomial and therefore a
quotient field with exactly `2^12 = 4096` elements.

For `alpha = 2`, independent exponentiation modulo `0x1053` confirmed
`alpha^4095 = 1` and `alpha^(4095/q) != 1` for each prime divisor
`q in {3, 5, 7, 13}` of 4095. Thus alpha has order 4095 and is primitive.
This independently validates the generator assumption required by the
logarithm tables.

### Candidate algorithm and table bounds

The candidate constructs:

- `_EXP[e] = alpha^e` for `0 <= e < 4095`.
- `_LOG[v] = e` for each nonzero `v` in `0..4095`; `_LOG[0] = -1` is a
  sentinel and is never indexed by the public arithmetic methods.

Independent inspection confirmed 4095 unique exponent entries, log values
from 0 through 4094 for nonzero elements, the expected `exp[0] == 1`,
`exp[1] == 2`, and wraparound from the last exponent to 1 after
multiplication by alpha. The candidate's own construction checks both return
to one after 4095 steps and completeness of nonzero log entries. Public
multiply, square, inverse, and power handle zero before log access; nonzero
exponents are reduced modulo 4095.

The identities used are valid in this field:

- Multiplication: `EXP[(LOG[a] + LOG[b]) mod 4095]`.
- Squaring: `EXP[(2 * LOG[a]) mod 4095]`.
- Inversion: `EXP[(-LOG[a]) mod 4095]`.
- Power: `EXP[(LOG[a] * exponent) mod 4095]` for nonzero `a`, with explicit
  zero handling matching the baseline, including `0^0 == 1`.

The table-building multiplier uses carryless multiplication followed by
polynomial long reduction, rather than calling either public field module.
The test oracle uses the same broad polynomial-reduction identity but a
separate implementation from the production baseline's incremental
shift/reduce loop. The arithmetic comparison is exhaustive, but this remains
finite-domain testing rather than a formal proof.

**Status: VERIFIED** for representation/modulus agreement, irreducibility,
primitive-generator order, table size/ranges/wraparound, and the operation
identities. No arithmetic correctness defect was found.

## 4. Test Coverage and Results

### Existing candidate coverage

The candidate test module covers:

- Every ordered multiplication pair: `4096 * 4096 = 16,777,216`, compared to
  an independently structured carryless-polynomial multiplication oracle.
- All 4096 squares, compared to baseline multiplication of equal operands.
- All 4095 nonzero inverses, compared to baseline inverse and independently
  checked by multiplying each result by its input with the reference oracle.
- Zero inverse exception.
- Invalid low/high field bounds and invalid value types.
- Multiplicative zero/one identities over all 4096 values.
- 4096 deterministic randomized baseline/candidate multiplication pairs.
- 4096 deterministic randomized baseline/candidate powers.

The field test asserts candidate square type errors and boundary failures for
selected operations. It does not independently enumerate every invalid type
for every public function; code inspection confirms that the candidate uses
the same validator in each public arithmetic function.

The candidate test module does not itself directly test `candidate.add`.
Addition's implementation is validated by inspection as XOR with the same
validation contract; the separate syndrome comparison below exercises it.

### Tests run in this audit

Command:

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -p no:cacheprovider -q tests/dqi_decoder/test_field_optimized.py tests/dqi_decoder/test_field.py tests/dqi_decoder/test_syndrome.py tests/dqi_decoder/test_full_decoder.py
```

Result: **39 passed, 13,597 subtests passed, 0 failed, 0 skipped, 48.61 s**.
The selected files include the optimized field, baseline field, dense/sparse
syndrome, and full-decoder tests. This was not a full repository test run and
did not include the P033 differential test file.

### Separate integration checks

- **Dense syndrome — VERIFIED for the checked workload:** independently
  evaluated all 70 syndromes for a deterministic 4095-symbol input with 35
  nonzero entries using candidate operations and compared the tuple to
  `compute_dqi_syndrome`; all entries matched. The P048 timed candidate
  syndrome helper implements the same Horner recurrence. This is one
  deterministic integration input, not exhaustive syndrome testing.
- **Full decoder outputs — VERIFIED for the four saved inputs:** patched
  candidate field operations into the arithmetic-owning modules, including
  `dqi_decoder.reversible_primitives`, and compared fresh full-decoder
  results for the recorded weight-1, 2, 17, and 35 patterns to fresh baseline
  results. All four `FullDecodeResult` values matched and had status
  `decoded`. This was a correctness check, not a performance measurement.
- **P048 harness decoder correctness — PARTIALLY VERIFIED:** its saved
  baseline and candidate result structures are equal for those four inputs.
  However, the harness's candidate patch omits a field-arithmetic-owning
  module on the full decoder path, as detailed in sections 5 and 6.

Exhaustive field arithmetic tests do not establish formal correctness for
arbitrary program integration, concurrency, or all possible decoder inputs.

## 5. Benchmark Reproduction and Integrity

### Harness design observed

The P048 harness defines five batches, three warmups per method per batch, and
30 measured repetitions per method per batch: 150 raw samples per method.
Each measured repetition shuffles all ten methods with a deterministic RNG
seed (`SEED + 1`); timings use `time.perf_counter_ns()`.

It uses deterministic seed 48048 and these workloads:

- 4096 multiplication pairs.
- 256 square inputs and 256 nonzero inverse inputs.
- One dense 4095-symbol vector with 35 nonzero entries.
- Four decoder input syndromes generated from error patterns with weights
  1, 2, 17, and 35.

Baseline and candidate operations receive the same corresponding arrays and
patterns. The timed square batch compares baseline `multiply(v, v)` with the
candidate's dedicated square operation. Warm operation methods return a
checksum or result, but most arithmetic/syndrome timing outputs are not
compared in a correctness gate before timing.

### Independent recomputation from raw samples

The following medians and ratios were recomputed directly from the 150 raw
samples per operation. The speedup is baseline median divided by candidate
median. Display values are rounded; calculations use the JSON values.

| Workload | Baseline median | Candidate median | Recomputed speedup | Raw sample counts |
|---|---:|---:|---:|---:|
| 4096 multiplications | 4.594735 ms | 1.116573 ms | 4.115x | 150 / 150 |
| 256 squarings | 0.283930 ms | 0.084792 ms | 3.349x | 150 / 150 |
| 256 inversions | 6.359319 ms | 0.091960 ms | 69.153x | 150 / 150 |
| Dense syndrome | 301.263024 ms | 87.686215 ms | 3.436x | 150 / 150 |
| Four-pattern decoder batch | 6236.229092 ms | 5365.749099 ms | 1.162x | 150 / 150 |

The recomputed ratios agree with the P048 report's warm-operation ratios to
the shown precision. Multiplication and dense-syndrome medians were also
favorable to the candidate in each of the five batches in the raw JSON. Raw
samples have substantial spread, especially for square/inverse and decoder
workloads; the report supplies medians and dispersion but no confidence
interval or cross-host replication.

### Correctness gate and benchmark coverage gaps

- **PARTIALLY VERIFIED:** the benchmark compares the four saved decoder
  outputs after measurement, but does not stop or mark the run invalid if
  `decoder_equal` is false.
- **UNVERIFIED by the harness:** candidate syndrome output is discarded
  during timing and is not compared with baseline before or after the timing
  loop. The independent equality check in section 4 supplies limited
  additional evidence.
- The helper `_candidate_polynomial_operations()` is defined but is not
  called by the workload or method list; polynomial-operation performance is
  not measured.
- The candidate decoder method patches module globals for each invocation,
  adding patch/restore work to the candidate timing that baseline does not
  perform. More importantly, it omits `dqi_decoder.reversible_primitives`
  from the patched modules. The decoder timing is therefore not a clean
  like-for-like measurement of a fully candidate-arithmetic decoder.
- The harness computes decoder syndromes using baseline arithmetic before
  decoder timing. This is appropriate for comparing decoder behavior on
  identical syndromes, but does not include candidate syndrome generation in
  the decoder end-to-end measurement.

### Cold import

Raw JSON contains 30 subprocess samples for each module. Direct recomputation
gives:

| Cold import sample set | Raw median |
|---|---:|
| Baseline field module | 114.748222 ms |
| Candidate field module | 125.873687 ms |
| Candidate-minus-baseline median difference | 11.125466 ms |

These subprocess timings include Python startup plus import. The harness runs
all baseline subprocesses first and all candidate subprocesses second, so
there is no interleaved cold-start order. The P048 report instead states
107.710 ms and 117.732 ms; neither median matches the raw arrays. The stated
approximately 10.023 ms difference also does not match the raw median
difference. Therefore, the report's exact cold-import values are
**UNVERIFIED / inconsistent with the raw artifact**. The raw sample set itself
does show a higher candidate median in this run.

## 6. Full-Decoder Performance Analysis

The reported 1.162x decoder ratio is arithmetically correct for the stored
timings, but it does not demonstrate a full decoder run using candidate
arithmetic throughout. The P048 `_patch_candidate_field_operations()` patches
`syndrome`, `polynomial`, `decoder`, `full_decoder`, `error_locations`,
`error_magnitudes`, and `locator_polynomial`. The classical full-decoder path
also executes the EEA and reversible polynomial primitives. In particular,
`dqi_decoder.reversible_primitives` imports `add` and `multiply` directly from
the baseline field module and is not patched by the harness. Reversible
polynomial and EEA calls therefore continue to use baseline arithmetic in
important parts of the candidate decoder timing. Some patched modules may
also be unrelated to the `decode_syndrome` call path.

The raw timing medians show a reduction from 6.236 s to 5.366 s per batch of
four patterns. This is a measured change in the harness's partially patched
candidate path, not a verified full-candidate decoder speedup. The benchmark
also times global monkeypatch installation/restoration only on the candidate
side. Both facts prevent attributing the result solely to field arithmetic.

As an Amdahl's-law illustration only, a 1.162x overall speed ratio is about a
14% reduction in measured elapsed time. If an affected component were
uniformly 4.115x faster, that ratio would correspond to roughly 18% of the
baseline time being affected. This estimate is **not** a measured decoder
profile: the decoder candidate was only partially patched, uses several
arithmetic operations with different speedups, and includes asymmetric patch
overhead.

Plausible remaining bottlenecks include Python-level control flow and
validation, reversible EEA state/trace construction, polynomial
register-copying, and repeated function calls. These are hypotheses based on
the inspected call structure, not profiled or measured bottleneck attribution.

**Status: PARTIALLY VERIFIED** for a decoder timing difference in the
benchmark's actual workload. **BLOCKED** for a claim that the recorded
1.162x is the full decoder's candidate-arithmetic speedup.

## 7. Memory and Initialization Analysis

The candidate eagerly constructs its tables at module import. The raw
artifact records:

- 4095 EXP entries; tuple size 32,808 bytes.
- 4096 LOG entries; tuple size 32,816 bytes.
- Sum of reported per-element `sys.getsizeof` values: 229,348 bytes.

The latter is an estimate based on individual element object sizes, not a
process-RSS or peak-allocation measurement. Adding the two tuple sizes yields
approximately 294,972 bytes by that accounting, but shared Python integer
objects and interpreter/module overhead make this not a precise incremental
resident-memory figure. The harness imports `tracemalloc` but does not use it.
Memory is therefore **PARTIALLY VERIFIED** as table-object metadata and
**UNVERIFIED** as actual process memory impact.

Within one interpreter, normal repeated imports use Python's module cache and
do not rebuild tables. Explicit reloads or separate processes rebuild them.
The tuples are immutable after construction; Python's import machinery
serializes the initial module execution per interpreter. Separate processes
build their own tables, while fork behavior and concurrent import/reload were
not measured.

The raw subprocess import medians indicate a candidate cold-import penalty,
but startup is included and the report's specific numbers conflict with raw
samples. No standalone table-build timer or repeated-import timing was
recorded.

## 8. Engineering and Integration Risks

| Risk | Assessment |
|---|---|
| Arithmetic semantics | **VERIFIED:** same polynomial basis/modulus and input domain; exhaustive tested operation equality. |
| Primitive generator/table assumptions | **VERIFIED:** independent order and table-coverage checks passed. |
| API compatibility | **PARTIALLY VERIFIED:** public common names/signatures and validation behavior align by inspection and targeted tests; no drop-in integration test across every consumer exists. |
| Default behavior | **VERIFIED:** candidate is isolated; production `field.py` and default call paths remain baseline. |
| Table memory | **PARTIALLY VERIFIED:** Python-object size metadata exists; actual process memory is unmeasured. |
| Cold import | **PARTIALLY VERIFIED:** raw data shows an added median import cost; report medians conflict with raw JSON, and timing includes process startup. |
| Repeated imports | **VERIFIED by Python module semantics, not benchmarked:** cached imports in one process do not repeat initialization; new processes do. |
| Thread/process contention | **UNVERIFIED:** no explicit concurrency tests; separate processes pay independent initialization. |
| Decoder candidate performance | **BLOCKED:** candidate benchmark omits `reversible_primitives` and includes asymmetric monkeypatch overhead. |
| Default integration risk | **NOT APPLICABLE to this audit:** no integration was performed or authorized. |

Before any integration consideration, require a benchmark that patches or
otherwise routes every relevant arithmetic call site consistently, performs
correctness checks before accepting timings, measures the real decoder path
with unchanged input patterns, and reports initialization/memory
measurements whose raw data and summaries agree. Owner approval remains
required; this audit does not authorize default replacement.

## 9. Optimization Hypotheses

The proposals below are experiment hypotheses, not established bottlenecks or
performance claims.

| Hypothesis ID / target | Expected benefit (hypothesis) | Correctness risks | Required owner review | Experiment design and metrics | Acceptance criteria |
|---|---|---|---|---|---|
| **P049-H1 — Complete candidate arithmetic routing:** `reversible_primitives` and the actual `decode_syndrome` call graph | A valid measurement of lookup arithmetic's end-to-end decoder effect; potentially greater than the partial-patch result if the EEA path is material | Missed imported aliases, altered globals leaking between runs, output parity | Mahin for mathematical assumptions; SeyamB for independent output verification; Yousuf for integration approval | Build an explicit arithmetic-callsite inventory; route candidate operations in all consumers or use a controlled dependency-injection design; validate syndromes, full result structures, positions and magnitudes before timing; interleave at least 30 repetitions; record per-stage timings and raw samples | All relevant field operations demonstrably use candidate functions during candidate runs; exact outputs match on deterministic and randomized valid decodable inputs; speedup confidence/dispersion supports a repeatable gain without correctness failures |
| **P049-H2 — Profile bounded EEA and reversible polynomial stages** | Identify whether field operations, validation, copies, traces, or dispatch dominate the full decoder, to target the next candidate instead of extrapolating from microbenchmarks | Profiler overhead, workload selection bias, perturbation of short operations | SeyamB for independent measurement review; Yousuf for architecture/integration approval | Profile baseline and fully candidate-routed paths over identical error-pattern distributions and weights; collect inclusive/exclusive time, call counts, allocations, stage latency, success/failure status | The suspected hotspot is supported by repeated profiles; any follow-on optimization improves end-to-end median and tail latency with matched outputs and repeated raw evidence |
| **P049-H3 — Candidate arithmetic on sparse syndrome workloads** | Determine whether candidate field operations compound with the existing sparse syndrome path for low-weight inputs | Sparse/dense representation, position bounds, zero entries, duplicated positions, syndrome convention | Mahin for syndrome convention; SeyamB for differential checks; Yousuf for interface approval | For identical sparse vectors, compare dense baseline, sparse baseline, and sparse using candidate arithmetic across documented weights/densities; validate all 70 outputs before timing; record latency, density, allocations, and crossover | Exact syndrome equality for all test vectors and boundary cases; reproducible end-to-end benefit over the currently selected path in an explicitly bounded workload range |
| **P049-H4 — Cold-start and table-memory measurement** | Establish whether eager table construction and memory cost are acceptable, or whether lazy/build strategy merits exploration | Import-time side effects, concurrency races if lazy initialization is proposed, noisy process-start measurements | Yousuf for runtime/integration expectations; SeyamB for reproducibility | Separate interpreter startup from module import/table construction where feasible; interleave randomized process order; record 30+ raw samples, `tracemalloc`, RSS where available, and warm repeated-import behavior | Raw samples reproduce reported summaries; startup, table-build, resident/peak memory, and repeated-import costs are separately stated and acceptable for the intended process lifetime |

These experiments stay within optimization hypothesis generation, candidate
validation, controlled measurement, and analysis. Mathematical proof
approval, independent verification ownership, quantum implementation, and
architecture/release approval remain with their designated owners.

## 10. Blockers and Owner Dependencies

1. **Benchmark blocker — BLOCKED:** repair the candidate decoder routing and
   asymmetric timing setup before treating 1.162x as a full-decoder result.
2. **Artifact consistency — PARTIALLY VERIFIED:** reconcile cold-import
   medians in the report with the actual raw samples, or regenerate both from
   one immutable run.
3. **Correctness gate — PARTIALLY VERIFIED:** make syndrome and decoder
   equality preconditions for performance acceptance rather than merely
   recorded booleans after timing.
4. **Integration review — BLOCKED pending owners:** this audit does not
   approve a default implementation change. Mahin retains mathematical
   derivation/proof review; SeyamB retains independent verification; Yousuf
   retains architecture, integration, compliance, and release decisions.
   Srijon's quantum compiler/circuit ownership is outside the scope of these
   classical measurements.
5. **No correctness blocker identified:** no mismatch was found in the
   finite-field arithmetic or the checked DQI outputs.

## 11. Final Disposition

**B — REQUIRES ADDITIONAL EVIDENCE**

The field candidate's mathematical basis and exhaustive arithmetic
comparisons are verified to the stated finite domains. Raw samples reproduce
the warm arithmetic and dense-syndrome ratios. However, the decoder
measurement is not a complete candidate-arithmetic run, and the report's
cold-import medians do not match the raw JSON. These are evidence-quality and
measurement-scope blockers, not a discovered field-arithmetic correctness
defect.

Keep the candidate opt-in. Do not infer quantum-circuit performance,
quantum-resource savings, official verifier compatibility, or competition
score impact from this classical audit.

## 12. Recommended Next Milestone

**P050 — Corrected Full-Path GF(2^12) Benchmark and Evidence Reconciliation**

1. Enumerate and verify all arithmetic call sites used by the full DQI
   decoder; ensure the candidate path includes `reversible_primitives`.
2. Add pre-timing equality gates for arithmetic batches, dense/sparse
   syndromes, and complete decoder outputs.
3. Benchmark identical deterministic inputs with symmetric harness overhead,
   randomized/interleaved execution order, warmups, raw samples, and
   dispersion summaries.
4. Reconcile report numbers from the immutable raw file and separately
   measure interpreter startup, candidate table build, memory, and repeated
   import behavior.
5. Run the focused decoder/syndrome regressions and obtain the designated
   independent and owner reviews before any integration decision.

No P050 implementation or integration is performed by this audit.
