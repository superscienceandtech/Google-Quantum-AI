# Team Branch Audit

**Audit branch:** `integration/team-quantum-ai-contributions`
**Remote fetch:** completed with `git fetch --prune origin`
**No team branch was pushed into directly.**

## Sonjoy — DQI

- Branch: `origin/feat/dqi-decoder`
- Tip: `39bc592b3c0c8bd12f704a0053a6e66629bdeb5a`
- Author: Sonjoy Das
- Bounded test result: 193 tests passed in detached audit worktree.
- Repository content: GF(2^12) field, polynomial, decoder, locator, error
  evaluator, error magnitudes, full-decoder orchestration, and reversible
  logical models.
- Classification: **NEEDS_REVISION / BLOCKED**
- Missing: composed Kickmix/DQI circuit, official register/wire mapping,
  gate-level ancilla cleanup proof, and official 102,400-shot evidence.
- No DQI `.kmb`, `.kmx`, or official full-run result exists on the branch.

## Shahriar Siyam — Verification

- Branch: `origin/seyamb/verification-engineering`
- Tip: `a982be395d79ffbcae1e5fa0c7699f7b3fd0be1e`
- Author: Shahriar Siyam
- Bounded test result: 27 pytest tests passed.
- Repository content: evidence authority models, SHA-256 records, safe paths,
  and immutable machine-readable reports.
- Classification: **READY_WITH_LIMITATIONS**
- Limitation: framework is synthetic evidence support, not an official
  verifier adapter or benchmark acceptance evidence.

## Srijon — Compiler

- Branch: `origin/feat/compiler-infrastructure`
- Tip: `6bf3ff2b4a97b691764deae45be33e4143a0f93b`
- Author: sdb-bd / Srijon Dey
- Bounded test result: 144 unittest tests passed.
- Repository content: KMX parser/serializer, adjacent rewrites, artifact
  handoff, subprocess isolation, compiler lifecycle, and SHA-256 utilities.
- Classification: **READY_WITH_LIMITATIONS**
- Limitation: native KMB/KMX lowering and official verifier adapters remain
  integration work rather than complete benchmark support.

## SeyamR — Benchmark Operations

- No remote branch specific to SeyamR was found.
- No attributable commits or isolated implementation could be audited.
- Classification: **NOT_FOUND**

## Sonjoy — INVSQRT optimization

- Branch: `origin/feat/invsqrt-optimization`
- Tip: `44f81ae566c71b5353ef98dcd0a0a31dd4613d55`
- Author: Sonjoy
- Bounded test result: 378 passed, 1 failed.
- Failure: `test_safe_download_uses_argument_array_and_unique_staging`
  rejected Windows-style output path and returned `BLOCKED` instead of
  `SUCCEEDED`.
- Classification: **READY_WITH_LIMITATIONS**
- Limitation: no verified INVSQRT optimization circuit or resource reduction;
  preserve the separately verified candidate.

## Overall team contribution status

Ready for integration:

- compiler infrastructure;
- verification framework;
- DQI source/test implementation as research-only;
- INVSQRT optimization research, with one known test failure.

Not ready for official integration:

- DQI quantum circuit;
- DFTHC-SOS team candidate;
- SeyamR benchmark automation branch.
