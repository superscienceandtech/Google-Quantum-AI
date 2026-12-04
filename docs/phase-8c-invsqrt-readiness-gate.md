# Phase 8C — INVSQRT Readiness Gate

**Decision: BLOCKED_PENDING_ARTIFACTS**

The official baseline is not ready. No official reference artifact or verifier
execution may be substituted with paper text or a local test double.

## Exact required artifacts

1. Official `invsqrt` verifier package/source and exact revision.
2. Competition Kickmix package and exact native binary/source revision.
3. Authoritative reference `.kmx` or `.kmb`.
4. Problem specification and official register/wire contract.
5. Canonical serialization and salt/hash behavior.
6. Kaggle image/runtime and dependency manifest.
7. Authorized solution/metadata or published reproducibility vector.
8. Expected baseline cost and official acceptance precision.
9. License/access and redistribution terms.

## Independent acceptance gate

Mark `READY_FOR_OFFICIAL_BASELINE` only when all following evidence exists:

- artifact bytes are present;
- each artifact is size/SHA-256 verified;
- an authoritative digest or signed source is available where possible;
- the exact official verifier package is executed unchanged;
- the exact official reference artifact is executed unchanged;
- register/layout/phase/cleanup behavior passes under official verifier rules;
- result cost is positive and finite;
- the official baseline cost is independently reproduced;
- at least one independent rerun uses the approved environment;
- private salts remain secret and are not published.

## Current status

No gate item can be confirmed. The handoff utility and baseline plan are
preparation mechanisms only.
