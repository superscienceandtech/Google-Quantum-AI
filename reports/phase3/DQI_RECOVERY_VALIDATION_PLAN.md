# DQI Recovery Validation Plan

- **Purpose:** staged evidence gates for evaluating the recovery design.
- **Current authorization:** documentation and read-only inspection only.

**Official full-scale verifier:** explicitly out of scope for this plan's
current execution.

## Fixed constraints

Any future reproduction of the approved baseline must retain:

- Shots: 102,400
- Batch size: 256
- Log2 delta: -128
- Workers: 1
- Timeout: 16 hours

Do not resume the interrupted run, reuse a partial result as a score, run
Candidate 002, or use altered parameters as a proxy for official acceptance.
The candidate, verifier, and Kickmix hashes must be checked and recorded
immediately before any separately authorized official run.

## Stage 1 — Static source and provenance review

**Actions**

- Review `DQI_VERIFIER_MEMORY_ANALYSIS.md` against the exact verifier bytes.
- Confirm the current candidate/verifier/Kickmix hashes match the recorded
  approved hashes.
- Trace allocation shapes, lifetime boundaries, and the CLI's actual
  `shots=None`, one-worker path.
- Record unknowns explicitly: Kickmix native state/workspace, per-batch
  release behavior, exact serialization peak, and absent RSS time series.

**Pass gate**

- No mismatch in approved artifact hashes.
- Every memory claim is labeled as measured, source-derived, or unknown.
- No source change is made during this stage.

## Stage 2 — Bounded non-official development tests

This stage requires separate project-lead authorization before running.
Use synthetic small circuits and in-memory input arrays only; do not invoke
the official sample candidate or full verifier command.

If `to_bits()` is changed in a separately approved branch, add focused tests
that:

1. Compare every output bit against an independent scalar reference for
   representative degrees and field values, including zero and maximum
   valid values.
2. Assert shape `(num_regs * degree, batch)`, Boolean dtype, little-endian
   bit ordering, and unchanged input arrays.
3. Cover batch size 1 and multiple values, plus non-contiguous inputs if the
   proposed implementation claims to support them.
4. Verify errors for invalid inputs only where the existing function
   contract defines them.

If a small synthetic Kickmix circuit is used, test only its declared
register/phase/cleanup contract. Its result is a development check, not
evidence of official candidate correctness.

## Stage 3 — Memory profiling

Requires separate authorization and an isolated environment. Start with
profiling the conversion helper on representative batch-shaped arrays, then
profile circuit load/hash and simulator execution as distinct phases where
safe.

Record:

- Exact source and input hashes.
- Process peak RSS and time series by phase and batch.
- System `MemAvailable`, swap use, cgroup limits/events, and host/WSL
  settings before and after.
- Runtime and CPU time.
- Whether RSS rises monotonically across successive batches, plateaus, or
  falls after batch completion.

Do not label a result an improvement until it is compared against a
repeatable baseline under equivalent conditions. A synthetic small circuit
cannot establish the full candidate's memory requirement. No profiling is
performed by this plan.

## Stage 4 — Regression and semantic validation

For any separately approved verifier source change:

- Run the focused conversion tests and the existing relevant local test
  suite.
- Compare changed and unmodified helper outputs for deterministic test
  vectors.
- Validate seed derivation, batch ordering, sampled-input shape, result
  aggregation, register restoration, ancilla cleanup, phase checks,
  operation counts, score formula, and error behavior.
- Confirm the verifier's displayed output contract remains byte-for-byte
  equivalent for controlled deterministic test fixtures, except for
  explicitly approved diagnostics.
- Recompute the verifier SHA-256 and update provenance. Do not claim the
  result represents the official verifier hash.

No correctness result from a micro-test replaces the official acceptance
check.

## Stage 5 — Independent correctness and resource review

Have a reviewer who did not implement the optimization inspect:

- The semantic equivalence argument and tests.
- Memory and runtime measurements, including all failed/partial runs.
- The exact artifact hashes and any divergence from the official verifier.
- Whether the proposed environment actually has the measured memory
  headroom and healthy swap.

The reviewer must distinguish successful test execution, successful
correctness verification, and official benchmark acceptance.

## Stage 6 — Updated readiness gate

Prepare a new readiness assessment only after stages 1–5 have evidence. It
must state:

- Which host and effective memory/swap limits will be used.
- Whether the swap I/O issue was resolved and how that was verified.
- The observed peak RSS and margin to available memory under comparable
  work.
- Candidate, verifier, and Kickmix hashes.
- Exact command, fixed parameters, timeout, output paths, and evidence
  capture procedure.
- Any code changes, new verifier hash, unresolved risks, and review status.

Only the project lead may decide whether to authorize a new single official
baseline attempt. This plan grants no such authorization.

## Stop conditions

Stop and report rather than proceed if:

- Any approved artifact hash differs.
- The selected environment's memory cap or usable headroom is unknown.
- Swap errors remain unexplained and the recovery depends on swap.
- RSS grows across batches without an identified bound.
- Tests expose semantic differences or cleanup failures.
- A proposed change alters benchmark parameters, seed behavior, or output
  contract.
- Required separate authorization is absent.

No official verifier, 102,400-shot run, Candidate 002 run, merge, or Kaggle
upload is authorized or performed by this plan.
