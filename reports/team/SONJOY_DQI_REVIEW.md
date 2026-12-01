# Sonjoy DQI Review

**Source:** `origin/feat/dqi-decoder`
**Tip:** `39bc592b3c0c8bd12f704a0053a6e66629bdeb5a`

## Implementation

The branch contains 193 bounded unittest tests and a substantial
GF(2^12), polynomial, locator, evaluator, magnitude, full-decoder,
and reversible-style implementation.

The suite passed 193/193 in a detached read-only worktree.

## Scientific status

- Classical decoder logic is substantially implemented.
- Finite-field and polynomial invariants have extensive focused coverage.
- The branch explicitly distinguishes classical register models from
  gate-level quantum reversibility.
- It does not provide a complete composed Kickmix circuit.
- It does not prove official register/wire mapping or scratch cleanup.
- It does not contain an official `.kmb` or `.kmx` candidate.
- No official 102,400-shot run or score was claimed.

## Classification

**NEEDS_REVISION / BLOCKED** for quantum candidate integration.

## Integration boundary

DQI source and tests are included only as Sonjoy-authored research
contributions. They must not be represented as a verified DQI candidate.
