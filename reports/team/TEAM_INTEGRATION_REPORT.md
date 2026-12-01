# Team Integration Report

**Integration branch:** `integration/team-quantum-ai-contributions`
**Base:** `origin/upgrade/quantum-compiler-next-generation`

## Integrated contributions

The branch includes merge commits for:

- compiler infrastructure: `origin/feat/compiler-infrastructure`;
- verification framework: `origin/seyamb/verification-engineering`;
- DQI research implementation: `origin/feat/dqi-decoder`;
- INVSQRT optimization research: `origin/feat/invsqrt-optimization`.

No team personal branch was pushed into directly.

## Conflict handling

The DQI and INVSQRT merges each conflicted only in `README.md`.
The integration README was resolved by preserving conservative upgrade
workflow statements and adding explicit DQI/INVSQRT evidence boundaries.
No team-authored source, test, or report content was rewritten to force a pass.

## Test status

- Upgrade typed IR suite: 14 passed.
- Verification framework suite: 27 passed.
- Compiler branch suite: 144 passed in a detached audit worktree.
- DQI branch suite: 193 passed in a detached audit worktree.
- DQI integrated branch suite: 193 passed in 477.512 seconds.
- INVSQRT branch suite: 378 passed, 1 failed at the Windows-style acquisition
  path test.
- Integrated INVSQRT/root scope: 756 passed, 1 failed, 7,787 subtests passed;
  the sole failure is the same Windows-style acquisition path test.

The aggregate root unittest discovery is not an accepted replacement for
branch-specific suite execution because it mixes isolated package roots.

## Evidence boundaries

DQI source is integrated as Sonjoy-authored research, not as an official
candidate. INVSQRT optimization source is research tooling, not a replacement
for the separately verified candidate.

No official verifier, 102,400-shot DQI run, full INVSQRT run, Kaggle upload,
push to a team personal branch, or merge into protected `main` was performed.
