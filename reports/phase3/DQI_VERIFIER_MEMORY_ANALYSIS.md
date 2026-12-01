# DQI Verifier Memory Analysis

**Scope:** source-level analysis only; the official verifier was not executed.
**Verifier:** `external/verifiers/dqi/verify_submission_dqi.py`
**Recorded verifier SHA-256:** `f14274bc0943fb9769ddb01131be6063191a15009fe1caf1d4bdd9fd25194e65`

## Executive findings

The confirmed incident peak was 6,620,916 KB RSS (about 6.31 GiB); the kernel
recorded 5,199,192 KB anonymous RSS for the Python process when it killed it.
The verifier's visible CLI path samples only 256 shots per batch, so it does
not appear to retain all 102,400 generated shot inputs. The largest evident
Python-side transient is the `to_bits()` conversion of the MBUC array, which
can create intermediate arrays on the order of hundreds of MiB per batch.
The circuit file itself is 886,118,180 bytes (about 0.825 GiB), and circuit
parsing, canonical serialization, and the native Kickmix simulator add
unquantified memory.

The available evidence does **not** locate the 6.31 GiB peak within these
components, establish a native leak, or demonstrate that any proposed source
change would prevent OOM. No optimization or memory improvement is claimed.

## Processing path

For the approved CLI configuration, `verify()` receives `shots=None`. It:

1. Validates parameters and computes circuit operation statistics.
2. Serializes the circuit into an in-memory `BytesIO` buffer to compute its
   canonical SHA-256.
3. Creates register mappings, field lookup tables, sampling probabilities,
   and seeds/tasks for each batch.
4. Processes 400 batches sequentially with `max_workers=1`.
5. In each batch, samples 256 test cases, creates a native
   `km.Simulator(batch_size=256)`, writes input values, runs the circuit,
   reads results, and returns scalar counts plus a small operation-count
   dictionary.

The simulator object is local to `run_batch()` and is not included in the
returned result. Python's results list therefore retains batch summaries,
not simulator objects or shot arrays. Whether native buffers are returned
to the allocator or operating system after each batch cannot be determined
from the shared library alone.

The verifier also has a `shots is not None` API path that accepts full
pre-generated arrays. That path is not used by the recorded CLI invocation
and should not be used to infer memory behavior of this incident.

## Allocation inventory

Sizes below use the approved default dimensions (`m=4095`, `n=70`,
`degree=12`, `batch=256`) and count array payload only; allocator metadata,
copies, alignment, and native-library allocations are excluded.

| Allocation or operation | Approximate size / complexity | Evidence and implications |
|---|---:|---|
| Loaded KMB file | 886,118,180 bytes on disk; parsed object size unmeasured | Native/Python circuit representation may be larger than file size; no multiplier is assumed. |
| Circuit hash serialization | `O(serialized circuit size)` temporary buffer | `_circuit_sha256()` serializes into `io.BytesIO`; exact serialized size and whether `getvalue()` copies are not measured. |
| Field antilog/log tables | About 32 KiB each as `int64` payload | Negligible relative to peak. |
| `mbuc` batch | `256 × 4095 × 8` = 8,386,560 bytes (about 8 MiB) | `int64`, allocated for one batch by `sample_shots()`. |
| `syndromes` batch | `256 × 70 × 8` = 143,360 bytes | `int64`; phase array is 256 booleans. |
| Per-shot field intermediates | At most dimensions based on `n=70` and error weight `k≤35` | Constructed inside the sampling loop, not for all shots at once. |
| `to_bits(mbuc, 12)` shift result | `256 × 4095 × 12 × 8` = 100,638,720 bytes (about 96 MiB) | The expression uses `int64` inputs/shifts. |
| `to_bits()` bitwise and Boolean results | Another wide integer result may overlap the shift temporary; Boolean payload is about 12 MiB | Exact peak depends on NumPy temporary lifetimes and whether transpose/reshape makes a copy. |
| All-batch seed array | `400 × 2 × 4 × 8` = 25,600 bytes | Small `uint64` metadata; tasks and returned dictionaries are also small. |
| Kickmix simulator state/workspace | Unknown | Kickmix implementation is only available as a `.so`; source-level dimensions and peak cannot be inspected here. |

`to_bits()` returns a Boolean array with shape `(num_regs * degree, batch)`
and little-endian bit order per field element. For the MBUC input that output
contains 12,579,840 Boolean values, about 12 MiB. During conversion, two
integer-sized arrays of roughly 96 MiB each may coexist. This is a plausible
temporary-memory contributor, not an explanation for the entire measured
multi-GiB peak.

## Growth and retention analysis

- Shot input generation is batch-bounded on the actual CLI path:
  `sample_shots(..., batch_size, ...)`.
- Seed/task metadata and operation summaries grow with the number of batches,
  `O(num_shots / batch_size)`, but the configured 400 batches imply only
  small Python objects and a 25.6 KB seed array.
- Candidate circuit data is retained for verification and may dominate the
  baseline before simulation. Its in-memory representation is unknown.
- A new native simulator is constructed per batch. The Python references are
  scoped to a call, but that does not prove that native allocations are
  released or that RSS decreases between calls.
- The incident has no per-batch RSS series. It cannot distinguish an
  allocation proportional to circuit size, a large fixed simulator
  workspace, cumulative allocator retention, or concurrent system pressure.

## Potential optimization point (not implemented)

The narrowest visible candidate is `to_bits()` in the verifier. Its current
three-dimensional `int64` broadcast can use materially more temporary memory
than the required Boolean output. If profiling identifies it as worthwhile,
a follow-up could construct the bit planes one bit at a time into a pre-sized
Boolean output, keeping only a two-dimensional scratch array instead of
multiple `(batch, num_regs, degree)` integer arrays.

This is only a hypothesis. A loop may affect runtime, and the savings have
not been measured. Any implementation changes the verifier hash and therefore
cannot be substituted into the already approved official-baseline
configuration without separate review and explicit authorization.

## Required invariants for any future change

1. Preserve the existing output shape `(num_regs * degree, batch)`.
2. Preserve `bool` dtype and the current least-significant-bit-first ordering.
3. Preserve values for zero, maximum field values, and all supported degrees
   and valid inputs.
4. Do not mutate input arrays.
5. Preserve register write behavior, syndrome restoration, ancilla cleanup,
   phase checks, operation counts, errors, score calculation, and seed
   derivation.
6. Demonstrate memory and runtime behavior with measurements; do not infer a
   verified improvement from smaller array arithmetic alone.

## Evidence limits

Measured facts and OOM evidence are recorded in
`DQI_BASELINE_FAILURE_FORENSICS.md`. The file size and Python array estimates
above are source-derived. Kickmix state memory, exact serialization peak,
time-resolved RSS, and memory released between batches are unknown. No source
change, test, or official run was performed for this analysis.
