# INVSQRT-001 — Independent Branch State & Optimization Readiness Audit

## 1. Executive Summary

**Final disposition: B — REQUIRES ADDITIONAL EVIDENCE**

The active checkout is the expected `feat/invsqrt-optimization` branch at
`44f81ae566c71b5353ef98dcd0a0a31dd4613d55`, tracking
`origin/feat/invsqrt-optimization` with zero ahead/behind commits. There are no
staged or tracked worktree modifications. Existing untracked DQI directories
and Python caches are present and were preserved; the DQI directories contain
only `__pycache__` files, not DQI source, tests, or benchmark scripts.

The branch contains a substantial classical INVSQRT research and experiment
framework: a paper-level Decimal reference, a source-derived fixed-point
emulator, differential and numerical validation, candidate search and
experiment-record infrastructure, a P010 candidate register, the P011 C01
range audit, P016 interval partition validation, P017 scalar register-width
analysis, and P013–P015 artifact/acquisition safeguards.

Historical reports document exhaustive full-domain scalar-model comparisons
and range analyses. These are not quantum-circuit equivalence or official
verifier results. The fixed-point emulator is locked to the baseline precision
and a public-mirror source identity; the mirror's competition origin is not
authenticated. The canonical verifier, reference circuit, sample submission,
Kickmix runtime, and official resource backend are absent from this checkout.
Accordingly, circuit implementation, official acceptance, and quantum
resource optimization remain blocked.

All 10 tracked INVSQRT test modules were run: **378 passed, 1 failed**. The
failure is a cross-platform staging-path expectation in
`test_safe_download_uses_argument_array_and_unique_staging`: its Windows-style
path is rejected on this Linux runtime because the adapter constructs a
native `Path` without normalizing backslash separators. This audit did not
modify that code or test.

Classical optimization hypothesis development can proceed only within the
validated scalar model and with evidence labels kept explicit. Width
observations can motivate isolated classical prototypes; they do not
establish that circuit registers can be narrowed. Any circuit-level
optimization or official score claim is blocked on authoritative artifacts,
supported backend/runtime, verifier semantics, and owner approvals.

## 2. Repository State

### Baseline

| Item | Observed |
|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` |
| Active branch | `feat/invsqrt-optimization` |
| HEAD | `44f81ae566c71b5353ef98dcd0a0a31dd4613d55` |
| Latest commit | `Add INVSQRT optimization research and tooling` |
| Upstream | `origin/feat/invsqrt-optimization` |
| Ahead/behind | `0 / 0` |
| Staged changes | None |
| Tracked unstaged changes | None |
| Pre-existing untracked paths | `benchmarks/`, `src/dqi_decoder/`, `tests/dqi_decoder/`, `src/invsqrt_opt/__pycache__/`, `src/invsqrt_opt/candidates/__pycache__/`, `tests/__pycache__/` |

`src/dqi_decoder/`, `tests/dqi_decoder/`, and `benchmarks/dqi_decoder/` are
untracked cross-branch DQI directories. A read-only file listing found no
non-cache files within those DQI directories; they contain generated DQI
`__pycache__` bytecode only. `src/invsqrt_opt/` itself is tracked; only its
cache directories are untracked. All such paths were left untouched.

### Documentation and primary artifacts

The tracked INVSQRT research documents in this checkout are:

- `INVSQRT_ALGORITHM_AND_OPTIMIZATION_STRATEGY.md`
- `INVSQRT_CLASSICAL_REFERENCE_IMPLEMENTATION.md`
- `INVSQRT_FIXED_POINT_EMULATOR_VALIDATION.md`
- `INVSQRT_FIXED_POINT_SEMANTICS_AND_EMULATOR_READINESS.md`
- `INVSQRT_OPTIMIZATION_CANDIDATE_REGISTER.md`
- `INVSQRT_P011_CANDIDATE_PROTOTYPE_REPORT.md`
- `INVSQRT_P012_CIRCUIT_BACKEND_READINESS_REPORT.md`
- `INVSQRT_P013_CANONICAL_ARTIFACT_PROVENANCE_REPORT.md`
- `INVSQRT_P014_AUTHORITATIVE_COMPETITION_IDENTITY_AND_ACQUISITION_REPORT.md`
- `INVSQRT_P015_KAGGLE_ACQUISITION_ADAPTER_REPORT.md`
- `INVSQRT_P016_C01_RANGE_AUDIT_VALIDATION_REPORT.md`
- `INVSQRT_P017_REGISTER_WIDTH_ANALYSIS_REPORT.md`

The following paths referenced by the reports are absent in this branch:
`docs/COMPETITION_REQUIREMENTS_MATRIX.md`,
`docs/OFFICIAL_VERIFIER_API_REFERENCE.md`,
`docs/TEAM/BENCHMARKS/INVSQRT.md`,
`docs/DEPENDENCY_COMPATIBILITY_REPORT.md`, and
`docs/TEAM_OWNERSHIP_AND_DELIVERABLES.md`.

The expected local primary artifacts are also absent:

- `external/verifiers/invsqrt/verify_submission_invsqrt.py`
- `external/verifiers/invsqrt/nr_reference_circuit.py`
- `external/sample_submission/invsqrt.kmb`
- `external/kickmix/kickmix.so`

`kickmix` is not importable in the active Python environment. NumPy and pytest
are importable.

**Status: VERIFIED** for branch/HEAD/tracking/worktree and file-presence
observations at audit time. **Status: UNVERIFIED** for official artifact
provenance and primary verifier behavior.

## 3. Existing Architecture

### Mathematical and numerical models

| Module | Responsibility |
|---|---|
| `contract.py` | Machine-readable INVSQRT domain/parameter contract, input validation, and circuit metadata contract. |
| `reference_math.py` | P007 high-precision `Decimal` model of normalized piecewise cubic approximation plus one real-arithmetic Newton step; separate inverse-square-root and phase oracles. |
| `numerical_validation.py` | Deterministic sampled or full-domain error analysis of the paper-level model against the Decimal oracle, including boundary/error summaries. |
| `fixed_point.py` | P008 integer model of the pinned reference's finite-width scalar pipeline, returning stage registers and a 40-bit phase-turn numerator. Only the default benchmark precision and `n_p=10` are supported. |
| `fixed_point_differential.py` | Opt-in full-domain comparison against a hash-pinned public-mirror Python model; fetches pinned source and checks hashes before extracting pure-model definitions. |
| `candidates/c01_range_audit.py` | P011 observational baseline range/truncation analyzer and P016 normalized interval-partition audit; does not change arithmetic. |
| `register_width_analysis.py` | P017 observed intermediate extrema, unsigned/signed widths, scaling metadata, partition extrema, and explicit unmapped-circuit status. |

Executable module entry points are present for
`numerical_validation.py`, `fixed_point_differential.py`, and
`candidates/c01_range_audit.py`. `register_width_analysis.py` exposes an API
used by the range-analysis workflow rather than a standalone optimization
candidate.

### Candidate generation and experiment framework

- `search_space.py`, `configurations.py`, and `strategies.py` define typed
  parameter spaces, canonical fingerprints, and seeded grid/random
  configuration generation.
- `models.py` defines candidate, experiment, status, metric, and provenance
  models.
- `backend.py` defines circuit/backend operations; the default
  `UnavailableBackend` fails closed.
- `execution.py` constrains lifecycle state transitions.
- `runner.py` orchestrates configuration validation, optional backend
  construction, metrics, compilation, verifier requests, and persistence.
- `records.py` and `comparison.py` persist and rank evidence-bearing
  experiment records.
- `score.py` implements the repository-local score formula; it is not an
  independent official metric implementation.

### Provenance, verification, and acquisition

- `verifier.py` defines artifact discovery and verifier request/result
  contracts, plus unavailable and test-double adapters. The test double cannot
  establish an official pass; pass promotion requires executed evidence,
  checksum, provenance, and references.
- `artifacts.py` records artifact hashes and distinguishes integrity,
  compatibility, tracking, and source-provenance states.
- `kaggle_acquisition.py` provides a fail-closed, staged acquisition adapter
  with authentication-probe gating, bounded subprocess handling, archive
  safety checks, explicit role mapping, and P005 handoff. No real acquisition
  was performed.
- `__init__.py` exports these package APIs.

**Status: VERIFIED** that this is a classical research/experiment framework
with explicit unavailable backend/verifier paths. **BLOCKED** for circuit
construction, simulation, resource measurement, and official verification.

## 4. Completed Work

The documents and source show these milestones as completed, subject to their
evidence qualifications:

1. **P007:** high-precision paper-level real-arithmetic model and numerical
   validation tooling. The report records an exhaustive run across 3,133,452
   inputs and a maximum relative error near the paper-reported value. This is
   scalar numerical evidence, not a circuit result.
2. **P008:** source-derived fixed-point scalar emulator. It models
   normalization, four coefficient cases, row truncation, Horner arithmetic,
   bitwise square, Newton correction, denormalization, and phase numerator.
   The implementation explicitly rejects non-default precision and
   unsupported `n_p`.
3. **P009:** hash-pinned differential tooling and static boundary regression
   vectors. Reports document two full-domain comparisons against the
   public-mirror Python model with zero integer-output mismatches. The
   mirror's source bytes are hash-pinned; its origin as the exact competition
   artifact is not authenticated.
4. **P010:** ten isolated optimization hypotheses, evidence gates,
   prioritization, and experiment specifications. No P010 resource
   optimization was implemented.
5. **P011 / P010-C01:** full-domain scalar range and truncation-margin
   analysis. The report records 3,133,452 inputs and zero mismatches across
   six reconstruction checks. No width change was implemented.
6. **P012:** backend readiness review; circuit execution remains blocked.
7. **P013–P015:** provenance-aware artifact inventory, recovered competition
   slug/reporting, and safe Kaggle acquisition tooling. Actual official
   artifact acquisition remains blocked.
8. **P016:** full-domain normalized interval partition audit against the
   existing fixed-point emulator, recorded as zero mismatches. This is not a
   circuit-control validation.
9. **P017:** full-domain scalar intermediate-width inventory, recorded as
   3,133,452 inputs and zero inventory/partition mismatches. Potential
   narrower scalar ranges are explicitly marked as requiring canonical
   circuit mapping.

The P011, P016, and P017 full-domain figures above are historical report
evidence; the full scans were not repeated during this audit. **Status:
PARTIALLY VERIFIED** (implementation and reports inspected, historical runs
not reproduced here). No optimization candidate has measured circuit
resource or official-score improvement.

## 5. Test Results

### Command run

```text
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -p no:cacheprovider -q tests/test_artifact_intake.py tests/test_c01_range_audit.py tests/test_contract.py tests/test_fixed_point.py tests/test_fixed_point_differential.py tests/test_foundation.py tests/test_kaggle_acquisition.py tests/test_reference_math.py tests/test_register_width_analysis.py tests/test_search_execution.py
```

### Result

| Result | Count |
|---|---:|
| Passed | 378 |
| Failed | 1 |
| Skipped | 0 |
| Runtime | 5.40 s |

The single failure is
`tests/test_kaggle_acquisition.py::test_safe_download_uses_argument_array_and_unique_staging`
(assertion at line 187). The test passes
`external\\acquisition-staging\\invsqrt` and expects a successful mocked
download. In this Linux environment, `_validate_output_directory` converts
that string with `Path(output_directory)`; backslashes remain literal
characters, so the resulting path is outside the approved staging root and
preflight blocks the download. This is a path-normalization/platform
compatibility issue in the acquisition adapter, not evidence of a fixed-point
arithmetic mismatch. It remains unfixed as required by the audit-only scope.

The selected command covers all 10 tracked root-level INVSQRT test modules,
including fixed-point, source-model boundary vectors, numerical reference,
C01/P016 range and partition logic, P017 width analysis, artifact readiness,
and experiment infrastructure. It does not run untracked DQI cache contents
or an official verifier.

**Status: PARTIALLY VERIFIED** for the test suite: the numerical and
infrastructure tests passed, but the suite is not fully green. No production
files were changed to address the failure.

## 6. Numerical Correctness Assessment

### Fixed-point semantics

The current fixed-point model supports the benchmark's documented
configuration only:

| Precision element | Supported value |
|---|---:|
| `n_p` | 10 |
| Delta precision | 14 bits |
| Coefficient/Horner precision | 17 bits |
| Square precision | 28 bits |
| Product precision | 28 bits |
| Result precision | 29 bits |
| Returned phase numerator width | 40 bits |

The integer model uses source-defined coefficient conversion, per-row
low-column truncation without rounding, unsigned Horner subtracts with
overflow checks, the source-defined square construction, Newton correction,
and shift-based denormalization. It is intentionally not a general
configurable precision emulator: alternate widths and `n_p` values are
rejected.

The P007 Decimal model is a distinct real-arithmetic reference with a
50-digit default context. `numerical_validation.py` measures approximation
error against `1/sqrt(x)` and reports whether a run is sampled or exhaustive.
It does not emulate finite-width circuit arithmetic.

### Evidence and limitations

- **VERIFIED:** current tests include exact coefficient vectors, golden
  fixed-point outputs, interval cases, truncation/overflow boundaries,
  invalid input rejection, deterministic output, paper-model boundary
  validation, and 132 pinned-source model vectors.
- **PARTIALLY VERIFIED:** P009 reports exhaustive equality of the local
  fixed-point model with a hash-pinned mirror's pure Python model over the
  complete valid domain. The corresponding historical full-domain execution
  was not repeated now; the competition origin of the mirror is unauthenticated.
- **PARTIALLY VERIFIED:** P011/P016/P017 report exhaustive scans of the
  unchanged scalar model and zero mismatch counts. They do not model circuit
  carries, reversible operations, phase gates, measurement/uncomputation, or
  physical register allocation.
- **UNVERIFIED:** official circuit equivalence, official verifier acceptance,
  actual phase accumulator semantics, and exact comparator/wrap behavior.
- **BLOCKED:** independent circuit simulation and official full-domain
  validation because the canonical source artifacts and Kickmix runtime are
  missing.

No correctness concern was found in the tested classical fixed-point
arithmetic. That conclusion is scoped to the local model and mirror-qualified
evidence, not a proof of the official circuit.

## 7. Competition Requirements and Precision Constraints

`OFFICIAL_INVSQRT_SPEC` in the repository encodes:

- Integer input domain `1..3,133,452` inclusive.
- `n_p = 10`, `beta = 1`, and a 22-bit named register `"x"`.
- 64 shots per input and 200,540,928 total shots.
- 24-bit precision metadata.
- Target phase description `exp(2*pi*i*beta/sqrt(x))`.
- A stated tolerance of `2^-24 beta/sqrt(x)` turns.
- Input and work-register restoration requirements.

The strategy document describes the all-input/all-shot zero-failure
requirement, phase comparison in 64-bit fixed-point units, and a target
integer involving `floor(2^65 beta/sqrt(x))`. However, the cited requirements
matrix, verifier API reference, team benchmark contract, official verifier,
and metric source are absent from this checkout. Those values are therefore
**REPOSITORY-IMPLEMENTED / PAPER- OR REPORT-DESCRIBED**, not independently
verified against primary official code. The exact modulo-one distance,
rounding/tie, wrap, and acceptance inequality are **UNVERIFIED**.

The local score helper computes a repository-defined product of qubit count
and Toffoli/T-equivalent cost. Without the official counter and metric source,
its precise official accounting remains **UNVERIFIED**. No classical runtime,
Decimal error, range saving, or modeled width can be converted into a
quantum-resource or competition-score claim.

The immutable public mirror commit/hash evidence is useful for reproducible
model comparison, but mirror-authored origin statements are not official
authentication. P013–P015 document absent authenticated acquisition. No
Kaggle download was attempted during this audit.

## 8. Optimization Opportunities

The candidates below are research hypotheses derived from the inspected
candidate register and P017 results. None is a measured circuit improvement.

| Hypothesis / target | Expected value | Correctness and measurement gates | Ownership |
|---|---|---|---|
| **INVSQRT-H1 — Isolated scalar intermediate-width prototype** (P017 `coefficient_c1/c2/c3`, `horner_r1/r2`, `mantissa_product`) | Determine whether observed unused scalar high bits can be represented more narrowly in a separately versioned classical model. | Compare every affected stage and final output across all 3,133,452 inputs, including boundary/carry/truncation cases; collect mismatch/overflow counts and runtime. Treat as scalar-only unless a canonical circuit mapping exists. | Sonjoy: candidate generation/controlled experiment; Mahin: bound/equivalence proof review; SeyamB: independent checking; Yousuf: integration approval. |
| **INVSQRT-H2 — Exact Horner row specialization** (C04) | Explore savings from constant/fixed-control row structure without changing coefficients, operation order, or truncation placement. | Exhaust legal row patterns and all domain inputs in the classical prototype; compare register-by-register outputs. Circuit benefit requires Srijon's backend and official resource counter. | Sonjoy: prototype/experiment; Mahin: arithmetic proof; Srijon: circuit/compiler; SeyamB: independent verification; Yousuf: integration. |
| **INVSQRT-H3 — QROM/selector factoring** (C03) | Explore a smaller reversible selector or coefficient table network. | Preserve exact four coefficient words, half-open interval boundaries, selector restoration, and clean work bits. Requires an actual circuit and resource measurement. | Sonjoy: hypothesis/evidence; Mahin: logic proof; Srijon: circuit/compiler; SeyamB: verification; Yousuf: architecture/release. |
| **INVSQRT-H4 — Newton product/precision study** (C05) | Test whether intermediate scaling or precision changes can reduce work while retaining exact finite-width outputs or a proven phase bound. | Do not reassociate products or move truncation by real-algebra reasoning alone. Require stage-wise full-domain comparison and an error budget against official phase semantics. | Sonjoy: isolated experiment; Mahin: mathematical derivation/proof; SeyamB: independent verification; Yousuf: integration. |
| **INVSQRT-H5 — Normalization/control factoring** (C07) | Investigate simplification of pair-zero and interval controls. | Preserve normalized bits, shift count, all four region boundaries, and cleanup. Requires exhaustive scalar boundary checks then circuit synthesis/resources. | Sonjoy: hypothesis; Mahin: proof; Srijon: circuit/compiler; SeyamB: verification; Yousuf: integration. |
| **INVSQRT-H6 — Approximation polynomial/degree study** (C09) | Search alternative interval/degree/coefficient trade-offs in a separate numerical model. | Establish a rigorous uniform error bound, quantized coefficient behavior, full-domain fixed-point effect, then official phase acceptance. Do not copy a fitted polynomial into production without proof. | Sonjoy: candidate/numerical search; Mahin: approximation proof; SeyamB: independent validation; Srijon: circuit implementation only after approval; Yousuf: architecture/release. |
| **INVSQRT-H7 — Phase synthesis tolerance allocation** (C08) | Potentially reduce rotation-synthesis cost under an explicit total phase-error budget. | Blocked until authoritative verifier comparator, phase units, synthesis interface, and official resource counts are available. | Sonjoy: experiment analysis; Mahin: error proof; Srijon: synthesis; SeyamB: verifier checks; Yousuf: integration/release. |

`C02` row pruning is circuit-specific; only controls proved identically zero
may be removed. `C10` Newton-correction removal is rejected by the existing
candidate register absent a full error proof. These are not recommended for
immediate implementation.

### Classical versus quantum optimization

Classical work can safely explore deterministic parameter sweeps, exact
fixed-point alternatives, model-level widths, polynomial error, timing,
memory, and reproducibility. Such experiments must use isolated candidate
versions, preserve the baseline, and include exact-input/output equivalence or
an explicit phase error bound.

Quantum-circuit optimization—QROM factoring, gate/ancilla scheduling,
uncomputation, reversible multiplier design, and rotation synthesis—requires
the real circuit/compiler/backend, a canonical artifact, exact verifier
semantics, and resource instrumentation. Classical benchmark speedups or
integer-range reductions do not imply fewer qubits, gates, Toffolis, T gates,
or a higher competition score.

## 9. Blockers and Dependencies

1. **BLOCKED — canonical source authenticity:** the public mirror is
   hash-pinned but not independently authenticated as the exact competition
   distribution.
2. **BLOCKED — verifier and metric:** official verifier, phase comparator,
   score/resource implementation, and exact input/output parser are absent.
3. **BLOCKED — circuit runtime:** Kickmix and the sample/reference circuits
   are absent; no construction, simulation, compile, or resource measurement
   is possible here.
4. **BLOCKED — candidate-to-circuit correspondence:** P017 scalar extrema
   have no canonical circuit register mapping and cannot authorize width
   reduction.
5. **PARTIALLY VERIFIED — baseline reproducibility:** source-model hashes and
   historical full-domain reports exist, but official origin is unresolved
   and historical full-domain runs were not reproduced during this audit.
6. **PARTIALLY VERIFIED — test readiness:** 378 tests passed and one
   acquisition path test failed under the current Linux runtime. Cross-platform
   behavior needs a controlled fix and retest, outside this audit.
7. **UNVERIFIED — error budget:** the available paper-level Newton relation
   does not account for fixed-point truncation, coefficient quantization, or
   phase synthesis against the actual verifier comparator.

Owner boundaries remain: Mahin owns mathematical derivations/proof approval;
Srijon owns quantum circuit/compiler implementation; SeyamB owns independent
verification; Yousuf owns architecture, integration, compliance, and release.
This audit makes no ownership change and does not request that Sonjoy take
over those responsibilities.

## 10. Recommended Next Milestone

**INVSQRT-002 — Evidence-Gated Classical Candidate Study**

1. Preserve the fixed-point baseline and create one separately identified
   classical candidate at a time; the first plausible experiment is a
   model-level width/precision variant motivated by P017, with no circuit
   savings claim.
2. Require Mahin's review of the proposed bound or equivalence claim before
   treating the model transformation as mathematically justified.
3. Compare every affected intermediate and final integer output over the
   complete input domain when the candidate claims exact equivalence; for an
   approximate change, record a rigorous phase-error target and full-domain
   numerical evidence.
4. Use deterministic inputs/seeds, record raw timing samples, warmups,
   repetitions, environment, source hashes, and dispersion; do not infer
   circuit resources from classical latency.
5. In parallel, have the appropriate project owner resolve the acquisition
   path test's platform expectation and establish authorized access to
   canonical competition artifacts, verifier, Kickmix, and resource backend
   before any circuit-level optimization.
6. Obtain SeyamB's independent check and Yousuf's architecture/integration
   decision before promoting a candidate. Srijon remains responsible for any
   quantum-circuit/compiler work.

The P049 audit found the acquisition path portability failure but did not
change it. This milestone is a recommendation only; no candidate or
integration work is performed here.

## 11. Final Disposition

**B — REQUIRES ADDITIONAL EVIDENCE**

The branch is ready for carefully bounded, classical optimization
hypothesis development against the existing scalar model, but not for
circuit-level optimization, official verifier claims, or resource/score
comparisons. The failed cross-platform acquisition test, unauthenticated
reference provenance, missing canonical artifacts/runtime, and absent
official comparator/resource backend must remain explicit gates.

No production behavior, tests, benchmark scripts, or historical research
reports were modified by this audit.
