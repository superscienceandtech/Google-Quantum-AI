# DQI Memory Recovery Design

- **Decision state:** proposal only; project-lead approval required before any profiling, source change, or official retry.
- **Incident:** global OOM kill during the 102,400-shot DQI baseline.

**Benchmark parameters remain fixed:** 102,400 shots, batch size 256,
log2 delta -128, one worker, 16-hour timeout.

## Objective and constraints

Recover the ability to complete the approved DQI baseline without changing
the candidate, benchmark parameters, or correctness contract. The first
priority is to remove the demonstrated system-wide memory constraint and
investigate the observed swap I/O errors. Source optimization is conditional
on measurement, not a substitute for a sufficiently provisioned host.

This proposal does not authorize or perform a verifier run, candidate
execution, WSL/Windows configuration change, verifier edit, or candidate
change.

## Recommended approach: infrastructure first

### 1. Establish the effective memory envelope

Before any authorized work, collect:

- Windows host physical memory and available memory at the time of the
  proposed run.
- The effective WSL2 VM cap and swap settings, including any
  `%UserProfile%\.wslconfig`.
- Linux `MemTotal`, `MemAvailable`, swap totals, cgroup limits/events, and
  kernel version from the exact environment that would run the job.
- Concurrent workload and process memory at preflight.

The incident environment exposed about 7.67 GiB total Linux memory and a
2 GiB swap device. The measured process peak was about 6.31 GiB. This makes
the previous environment an unsafe choice, but it does not yield a precise
minimum safe host size. Reserve capacity above the observed process peak for
the OS, WSL, other services, and transient allocations; determine the margin
empirically before an official attempt.

Microsoft configuration controls and their lifecycle are summarized with
primary-source citations in `DQI_MEMORY_ARCHITECTURE_AUDIT.md`. Do not
blindly raise WSL memory: the Windows host must have that memory physically
available. A WSL setting change may require a VM shutdown/restart and could
interrupt other work; no such action is proposed here.

The current Windows snapshot showed only 2.64 GiB available. This is not an
incident-time measurement, but it means increasing the WSL memory cap on this
host should not be the first recovery action; it could increase contention
with Windows. Prefer a host with greater available memory or first reduce
unrelated host workloads, then remeasure before selecting a WSL cap.

### 2. Resolve swap reliability before relying on swap

The kernel logged read/write errors on `/dev/sdc` during the memory-pressure
event. The investigation did not determine its backing storage or whether it
was exhausted. The observed 2 GiB swap also differs from the direct 4 GiB
estimate using Microsoft's documented swap default and the current Windows
physical-memory reading; see the architecture audit. Identify the active WSL
swap configuration and check the
backing device and kernel logs before changing swap size. Increasing an
unhealthy swap device is not a recovery plan.

Swap is a safety margin, not a replacement for RAM at this workload's peak.
If it is changed later, record its backing path, size, health, and effective
settings after restart; obtain approval before modifying machine settings.

### 3. Isolate the workload

Use an otherwise idle, dedicated environment with a known memory budget.
Do not run unrelated large jobs concurrently. Record system-wide available
memory and per-process RSS throughout any separately authorized profiling.
The cgroup in the incident environment showed no configured `memory.max`;
the kernel reported `global_oom`, so setting a larger container limit alone
would not address the demonstrated system-wide exhaustion.

## Conditional verifier optimization

### Candidate location and problem

If staged profiling attributes a significant part of memory to input
conversion, the narrow candidate is
`external/verifiers/dqi/verify_submission_dqi.py`, function `to_bits()`.
For the approved MBUC batch, its broadcast `int64` shift tensor is about
96 MiB and the bitwise result may overlap it. This is a possible avoidable
temporary, not a proven cause of the OOM.

The only proposed implementation target is
`external/verifiers/dqi/verify_submission_dqi.py`, function `to_bits()`.
If separately approved, add focused tests in a new
`tests/test_dqi_verifier_memory.py`; the current test tree has no tests for
this official verifier helper. No source or test file is changed by this
design task.

### Minimal proposed change

After independent review only, consider filling a preallocated Boolean
`(num_regs * degree, batch)` output one bit plane at a time, using a
two-dimensional scratch operation per bit. This avoids materializing multiple
full `(batch, num_regs, degree)` `int64` arrays. The implementation should be
kept simple and limited to `to_bits()`; no changes to sampling, simulator
batching, scoring, or circuit behavior are proposed.

This would change the official verifier bytes and hash. Therefore:

- Do not use the changed verifier as a drop-in replacement for the approved
  baseline.
- Require project-lead approval, source review, tests, and new provenance
  before adopting it in any future workflow.
- Do not claim memory reduction until a controlled profile confirms it.

### Correctness invariants

- Same shape, Boolean dtype, and little-endian bit order.
- Exact element-for-element equality with the current conversion for valid
  arrays and supported degrees.
- No input mutation.
- Downstream simulator writes, syndrome preservation, ancilla cleanup, phase
  checks, operation counts, seeds, score, and error handling remain
  unchanged.

### Cleanup strategy

The verifier's Python `run_batch()` locals leave scope when a batch returns.
Adding `del` or forced garbage collection is not proven to release native
Kickmix buffers and may add overhead. Do not add cleanup calls speculatively.
First measure RSS across batches. If Kickmix exposes an explicit resource
release API, verify that API from authoritative installed source before
proposing its use; no such API is established by this checkout's shared
library alone.

## Recovery options compared

| Option | Assessment | Decision |
|---|---|---|
| Increase WSL memory cap | Potentially useful only if Windows host has sufficient available RAM; current cap is unknown. | Investigate and approve a specific setting, do not change now. |
| Increase or replace swap | Could help only if backing storage works; incident logs show swap I/O errors. | Diagnose device first; no blind increase. |
| Use a higher-memory dedicated host | Directly addresses the confirmed global OOM risk and avoids hidden competing workload. | Preferred first recovery path. |
| Reduce `to_bits()` temporaries | Plausible bounded improvement, but likely insufficient alone and not measured. | Conditional on profile, separate review and new verifier hash. |
| Add `del`, `gc.collect()`, or assume per-batch cleanup | No proof native allocator returns memory; may slow execution. | Not recommended without profiling. |
| Change shots, batch size, workers, delta, or timeout | Would violate the authorized configuration and alter reproducibility. | Prohibited. |

## Approval gates

The project lead must separately approve:

1. A concrete host/WSL configuration and swap-health investigation.
2. Any non-official profiling or development test that executes circuit
   simulation.
3. Any verifier optimization or hash change.
4. A new official baseline run after an updated readiness review.

Until then, preserve all official artifacts and the failed-run evidence; do
not retry or resume the interrupted execution.
