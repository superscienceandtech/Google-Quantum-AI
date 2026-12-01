# Repository and Environment Audit

**Phase:** 3A
**UTC date:** 2026-12-02

## Git state

- New readiness branch:
  `phase3/dqi-baseline-readiness`
- Branching base:
  `253c78bc0a68b8cdfcb45891677e2c8afa18b98d`
  (`origin/upgrade/quantum-compiler-next-generation`,
  merged PR #3)
- Repository remote:
  `https://github.com/superscienceandtech/Google-Quantum-AI.git`
- Open integration PR #3 state observed during audit: `MERGED`
  into `upgrade/quantum-compiler-next-generation`.
  The audit did not merge it.

The repository contains extensive pre-existing untracked work, external
competition artifacts, evidence files, submission files, and Python cache
directories. No reset or clean operation was performed.

## Worktrees

- Primary worktree:
  `/mnt/e/Main_Project_One0.01a/Google_Quantam_ai/Google-Quantum-AI`
- INVSQRT linked worktree remains at:
  `/home/yousuf/.copilot/session-state/ab98858e-3ff5-4a49-8ce3-057adf129466/files/invsqrt-add-row`
- No active background agent was identified as executing repository work.

## Environment

- Python:
  `3.13.15`
- NumPy:
  `2.5.5`
- pytest:
  `9.2.0`
- Kickmix:
  `0.1`
- Kickmix binary:
  `external/kickmix/kickmix.so`
- OS:
  Linux WSL2, x86_64
- Logical CPUs:
  `8`
- Memory:
  approximately `7.7 GiB`, `4.5 GiB` available cache shown at inspection
- Swap:
  `2.0 GiB`
- `/mnt/e` filesystem:
  `477 GiB`, approximately `86 GiB` available

The host memory is below the official verifier's former 30 GB Kaggle
expectation for parallel worker execution. Therefore a single worker is the
only inspected preparation target.

## DQI implementation status

Sonjoy's DQI source and tests are present through merged integration:

- GF(2^12) field arithmetic;
- polynomial arithmetic;
- classical decoder;
- reversible-style primitives;
- iterative EEA;
- locator/evaluator/magnitude stages;
- full classical integration.

The implementation is substantial at the classical/reversible-model level.
It is not a verified official DQI candidate circuit. No DQI `.kmb` or `.kmx`
candidate artifact is present on the integrated branch.

The official baseline artifacts are present:

- `external/sample_submission/dqi.kmb`
- `external/verifiers/dqi/verify_submission_dqi.py`
- `external/verifiers/dqi/dqi_reference_circuit.py`
- `external/kickmix/kickmix.so`

## Test evidence

Safe branch-local tests already completed:

- DQI decoder suite:
  `193 tests passed`
- Compiler infrastructure suite:
  `144 tests passed`
- Verification framework:
  `27 tests passed`
- Upgrade typed IR:
  `14 tests passed`

These are unit or integration evidence only. They do not establish official
DQI benchmark correctness.

## Risks

1. Official baseline execution requires explicit additional approval.
2. One-worker host memory is substantially lower than a 30 GB Kaggle worker
   environment.
3. Existing `docs/evidence/dqi_102400_w1_run1_*` placeholder files are zero
   bytes and provide no execution result.
4. No Candidate 002 `.kmb`/`.kmx` exists.
5. PR #3 merge status was externally changed; this audit recorded it without
   claiming the merge was locally authorized or re-verifying every merge file.
6. Official verifier and candidate artifacts must remain immutable.
