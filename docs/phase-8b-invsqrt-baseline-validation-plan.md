# Phase 8B — INVSQRT Baseline Validation Plan

- **Status:** PREPARATION ONLY; experiment is BLOCKED until authorized official
  artifacts and runtime are available.
- **Benchmark priority:** INVSQRT

## 1. Required official input

Obtain and hash:

- Competition verifier package and `ProblemSpecInvSqrt.for_n_p(10)`
  implementation.
- Authoritative reference `.kmx` or `.kmb` submission.
- Official baseline submission, if separate.
- `solution.csv` or `solution.parquet` row for the split.
- `metadata.json`.
- Competition Kickmix build.
- Kaggle runtime image/dependency identity.
- Salt vector or approved reproducibility seed; private salts must remain
  outside public repository files.

No paper example or locally generated circuit may serve as the official
reference.

## 2. Required verifier version

Record the exact `invsqrt` package/source revision, Kickmix commit/binary
revision, compiler/build identity, image digest, and file hashes.

The executable called must be unchanged official verifier code:

```python
verify_submission_invsqrt.verify(
    circuit,
    verify_submission_invsqrt.ProblemSpecInvSqrt.for_n_p(10),
    salt=salt,
)
```

## 3. Required runtime

Use the official Kaggle-compatible runtime identified by the obtained bundle.
Do not substitute the currently observed local CPython 3.12.3 environment.

## 4. Invocation

The authoritative metric invokes the verifier through the package call above
after `Circuit.from_file` parsing and shared file/register/operation checks.
The exact local harness invocation must wrap this call without changing
inputs, environment, salt, submission hash, or verifier code.

## 5. Expected output

The metric requires a mapping containing a numeric `score` and converts it
with `float(...)`. The score must be positive.

Additional fields and pass/failure semantics must come from the official
verifier package, not this plan.

## 6. Cost comparison

For the split:

```text
baseline_ratio = baseline_cost / verifier_cost
```

A valid official reference submission must reproduce the supplied baseline
cost and behavior under its authorized salt or published test vector.

The metric's global score is the geometric mean across benchmark rows; this
experiment validates INVSQRT separately first.

## 7. Correctness assertions

Before result acceptance, assert:

- The reference artifact hash matches the authoritative manifest.
- The circuit parses with the official Kickmix build.
- The official register/name/layout checks pass.
- The verifier accepts the unchanged reference artifact.
- Scratch/workspace and phase semantics pass as implemented by the official
  verifier.
- Output `score` is positive and finite.
- `baseline_cost / score` matches the supplied official baseline expectation
  within the official/verifier's defined precision.
- Repeated reruns use only approved published seeds or private salts through
  secure local handling.

## 8. Failure diagnostics

The harness must record only safe diagnostic fields:

- benchmark identifier
- artifact SHA-256
- Kickmix/verifier revision
- runtime/image identity
- bounded participant-visible verifier exception class/message
- cost and measured seconds

Do not publish private salts, credential values, or restricted challenge data.

## 9. Reproducibility

Record:

- Exact source and binary hashes
- Runtime environment
- Command and working directory
- Dependency manifest
- Artifact manifest
- Seed/salt provenance without secret values
- Complete official verifier output
- Independent rerun result

Reproducibility level 4 requires independent replay and an accepted
authoritative result, not merely deterministic local output.

## 10. Acceptance evidence

Mark the baseline complete only when:

1. The official verifier package is present and hash-verified.
2. The authoritative reference artifact is present and hash-verified.
3. The exact official runtime is reproduced.
4. The unchanged verifier accepts the artifact.
5. The official baseline cost is independently reproduced.
6. Failed and malformed cases use the official verifier's behavior.
7. No paper-only or locally generated artifact is substituted for the official
   reference.
