# Compiler Infrastructure Progress

- **Updated:** 2026-12-11
- **Owner:** Srijon
- **Branch:** `feat/compiler-infrastructure`
- **Last historical milestone HEAD:** `6c63c152972bd2e920ed72514dbb9bb7e4e1d6dd`
- **Deadline:** 2026-11-20

> Entries through the 2026-11-19 milestones are historical. The current audit
> continuation is recorded at the end of this log; current setup instructions
> are maintained in [compiler-packaging-milestone.md](compiler-packaging-milestone.md).

Evidence labels in this log use **VERIFIED LOCALLY**, **VERIFIED UPSTREAM**,
**VERIFIED OFFICIAL**, **PAPER-DERIVED**, **ENGINEERING PROPOSAL**,
**BLOCKED**, and **UNKNOWN**. They classify evidence, not project approval.

This log separates implemented work from proposed and blocked work. The
architecture/API evidence and full current-state analysis are in
[compiler-infrastructure-audit.md](compiler-infrastructure-audit.md);
the current evidence boundary proposal is in
[compiler-infrastructure-architecture.md](compiler-infrastructure-architecture.md);
environment reproduction details are in
[compiler-environment.md](compiler-environment.md); and dependency evidence
is in [compiler-dependencies.md](compiler-dependencies.md). The earlier
pinned-source and benchmark-contract record is
[kickmix-interface-benchmark-contract-dossier.md](kickmix-interface-benchmark-contract-dossier.md).

## Status summary

| Workstream | Evidence status | Evidence / next gate |
|---|---|---|
| Repository reconnaissance | **VERIFIED LOCALLY** | Current tree, branch, HEAD, README diff/hash, tracked/untracked inventory inspected. |
| Kickmix API reference | **VERIFIED UPSTREAM** | Dossier records source at Qualtran commit `f559b12af459e7e97e6c6c382434431c03b903c9`; this remains an upstream reference, not a project API. |
| Benchmark paper contracts | **PAPER-DERIVED** | Paper-described contracts are recorded; executable verifier/data-level specifics are **BLOCKED**. |
| Project architecture / IR | **BLOCKED** | No approved architecture or project IR in the visible committed tree. |
| SHA-256 artifact checker | **VERIFIED LOCALLY** | `tools/verify_sha256.py`; standard-library-only; bounded-memory hash, descriptor validation and explicit CLI outcomes. |
| Checker tests | **VERIFIED LOCALLY** | Thirteen historical `unittest` tests passed, including path-safe diagnostics, named-pipe and symlink regressions. |
| Compiler-neutral execution infrastructure | **ENGINEERING PROPOSAL** | `tools/compiler_infrastructure.py`; versioned contracts, injected execution/verification, artifact checks, deterministic manifests, and structured outcomes; tests use test doubles. |
| Infrastructure integration tests | **VERIFIED LOCALLY** | Standard-library tests exercise lifecycle behavior with explicit test doubles; no real compiler or official verifier is claimed. |
| Local KMX compiler / optimizer | **VERIFIED LOCALLY** | KMX parser, serializer, CLI, and adjacent-involution pass have focused tests; upstream differential execution is **BLOCKED**. |
| Global score aggregation | **VERIFIED OFFICIAL / VERIFIED LOCALLY** | The formula is sourced from the visible metric and implemented locally; complete scorer equivalence is **BLOCKED**. |
| Project build system | **BLOCKED** | No project build metadata or official competition execution entry point; a local KMX CLI exists. |
| Project-wide test system | **VERIFIED LOCALLY** | `unittest` covers local utilities, infrastructure, KMX, optimizer, and scoring helper; it is not an official benchmark system. |
| Official verifier/scorer | **BLOCKED** | No official implementation/interface or fixtures available in the checkout. |
| Benchmark adapters | **BLOCKED** | Must wait for authoritative schemas, registers, serialization and verifier contracts. |
| Dependency pinning | **BLOCKED** | No project dependency manifest or approved toolchain boundary. |
| Reproducible project baseline | **BLOCKED** | Requires a confirmed project entry point and architecture. |
| Architecture/environment/dependency reports | **VERIFIED LOCALLY** | Evidence-classified docs do not constitute an approved architecture or project build specification. |

## Prior Phase 7 audit snapshot (historical)

1. Reconfirmed branch and commit, `feat/compiler-infrastructure` at
   `7165220562da2bb34bf2700ee844ad4a312e3b13`.
2. Confirmed the branch is one local commit ahead of origin; did not push.
3. Confirmed committed files are `README.md`, `tests/test_verify_sha256.py`,
   and `tools/verify_sha256.py`; the existing dossier and these two new audit
   reports are untracked documentation.
4. Preserved the unstaged README change. Its observed SHA-256 is
   `1cebe91857b4aa99a3121fc41746d7e833e6a98f16f9ed926a42b80134fafc10`.
5. Replaced the separate pre-open `stat` check with descriptor-based open,
   `fstat`, `O_NONBLOCK`, and platform-supported `O_NOFOLLOW`.
   Added named-pipe and symlink regression tests.
6. Reran utility tests and syntax validation.
7. Created the source-backed infrastructure audit, architecture boundary
   proposal, environment record, dependency inventory, and this progress log.

## Validation record

Environment: Linux x86_64 under WSL2; Python 3.12.3; pip 24.0; g++ 13.3.0.
`uv` 0.12.19, Node.js 24.21.0, and GNU Make 4.3 are available. CMake, Bazel,
Bazelisk, pytest, and pybind11 were not available. AST inspection confirmed
that local Python code uses only the standard library and local `tools`
module. A Pylance MCP import/environment check was attempted but the service
transport failed; terminal AST inspection and actual test execution were used
instead. No dependencies were installed.

Commands and results:

| Command | Result |
|---|---|
| `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v` | Exit 0; `Ran 12 tests`; `OK`. |
| `python3 -B -c 'import ast, pathlib; paths=("tools/verify_sha256.py", "tests/test_verify_sha256.py"); [ast.parse(pathlib.Path(path).read_text()) for path in paths]; print("Syntax OK:", ", ".join(paths))'` | Exit 0; `Syntax OK: tools/verify_sha256.py, tests/test_verify_sha256.py`. |
| `sha256sum README.md` | `1cebe91857b4aa99a3121fc41746d7e833e6a98f16f9ed926a42b80134fafc10`; matches the protected pre-existing value. |
| Build / benchmark verifier | Not run; no project build entry point or authorized official verifier was available. |

No generated Python bytecode was found after validation. The tracked README
diff is the previously existing modification and remains untouched. Pylance
MCP import/syntax tools were unavailable due to a transport failure; import
inventory used Python AST and syntax was checked by AST parsing.

## Phase 7.2 continuation — process lifecycle and reproducibility

- Recovered on `feat/compiler-infrastructure` at HEAD
  `7165220562da2bb34bf2700ee844ad4a312e3b13`; no changes were staged.
  The README and Kickmix dossier hashes matched their protected values.
- Completed and tested the injectable `ProcessIsolationBackend` seam and the
  default `PosixProcessGroupBackend`. The subprocess executor now delegates
  process launch and cleanup through the selected backend and records its
  declared name, version, and containment scope. This is not a sandbox and
  custom backend declarations are not independently validated.
- Added an executable regression test that confirms cleanup of same-process-
  group descendants after a successful parent exit. The detached-descendant
  test continues to demonstrate that a child that creates a new session can
  outlive the default process-group backend.
- Fixed a reproduced request-semantics defect: secret-like request fields
  remain intact in the subprocess input, while their values are collected for
  redaction in returned diagnostics and manifest data.
- Verified the keyed configuration/request fingerprints and verified-stream
  verifier handoff from the existing continuation changes.
- Full local test command on 2026-11-19:
  `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v`;
  exit 0, 84 tests, `OK`. The test doubles and subprocess fixtures are
  infrastructure checks, not competition compiler or official verifier
  validation.
- Remains blocked: a real compiler/verifier/scorer and authoritative
  INVSQRT, DQI, or DFTHC-SOS adapter contracts are not available in the
  checkout. A clean checkout also cannot reproduce this infrastructure while
  its source, tests, and documentation remain untracked and staging/committing
  are prohibited.

## Next actions and dependencies

1. **Owner action — required:** supply or identify the approved technical
   architecture, including project module boundaries, compilation pipeline,
   IR decision, wire/register model, serialization ownership, error policy,
   determinism requirements, and build/test entry points.
2. **Competition-owner action — required:** provide an authorized immutable
   verifier/scorer package and invocation, submission contract, reference
   fixtures, and benchmark data schemas. Treat the previously observed Kaggle
   HTTP 401 only as an access limitation.
3. **After those decisions:** create and run a reproducible baseline build/test
   for the actual project entry point before implementing adapters.
4. **Then:** integrate confirmed Kickmix interfaces and add serialization and
   verification-boundary tests without modifying the official scoring logic.
5. **Finally:** implement each benchmark adapter only against its authoritative
   input/output and verifier contracts.

Compiler and benchmark implementation remains blocked by missing authoritative
contracts. Compiler-neutral request/execution/verification infrastructure is
now implemented as a clearly labelled proposal; it does not resolve or invent
those blocked project contracts.

## Change-control record

- Updated `tools/verify_sha256.py` to validate and read through an opened
  descriptor; platforms supporting `O_NOFOLLOW` reject symlinks and
  `O_NONBLOCK` prevents ordinary FIFO open from blocking. Updated tests with
  named-pipe and symlink regressions.
- Created `docs/compiler-infrastructure-audit.md` and
  `docs/compiler-infrastructure-progress.md`,
  `docs/compiler-infrastructure-architecture.md`,
  `docs/compiler-environment.md`, and `docs/compiler-dependencies.md`.
- Did not modify `README.md`, the existing Kickmix dossier, checker source, or
  tests.
- Did not stage or commit any documentation; did not push, merge, or change
  branches.

## Compiler-neutral infrastructure milestone — 2026-11-19

- Added `tools/compiler_infrastructure.py` with versioned request parsing,
  immutable JSON options, artifact references, execution/result contracts,
  injected executor/verifier protocols, descriptor-relative artifact access,
  exclusive run/manifest creation, deterministic manifests, post-execution
  integrity checks, and explicit success/failure/blocked outcomes.
- Added `tests/test_compiler_infrastructure.py`. Its named test doubles cover
  lifecycle outcomes; they are not compiler or official-verifier
  implementations. Filesystem regressions cover symlink escapes, FIFOs,
  duplicate/concurrent run IDs, concurrent manifest publication, corruption,
  input/output mutation, and partial failed output.
- Added `docs/compiler-infrastructure-core.md` and updated architecture,
  environment, dependency, and progress documentation.
- Validation observed on Python 3.12.3:
  - `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v`:
    exit 0, 53 tests, `OK`.
  - AST syntax validation for the utility and infrastructure source/test
    files: exit 0.
  - Changed-file whitespace check: exit 0.
  - Pylance diagnostics for `tools/compiler_infrastructure.py`: exit 0 with
    no diagnostics. Import inventory was verified through an AST audit.
- No dependencies were installed. No project build, real compiler, benchmark,
  or official verifier was available or claimed.

## Local KMX compiler milestone — 2026-11-19

- Added `tools/kickmix_compiler.py`: bounded KMX v2 parser/validator,
  deterministic serializer, structural resource summary, SHA-256 provenance,
  and non-overwriting CLI.
- Added `tools/participant_optimizer.py`: a deterministic adjacent identical
  involution cancellation pass with conservative guards.
- Added `tools/official_scoring.py`: the positive-cost geometric-mean formula
  from the retrieved metric source; row matching and verifier costs remain
  outside this helper.
- Added focused tests for syntax/serialization, deterministic provenance,
  output protection, score edge cases, and exhaustive small-state equivalence
  for the optimizer's supported subset.
- No benchmark adapter, KMB output, official verifier run, or competition
  compatibility claim was added. See the [completion matrix](implementation-completion-matrix.md)
  and [master completion report](master-implementation-completion-report.md).

## Final correctness, security, and compatibility audit — 2026-11-19

- Rechecked branch `feat/compiler-infrastructure`, HEAD
  `6c63c152972bd2e920ed72514dbb9bb7e4e1d6dd`, and upstream tracking; no
  changes were staged. The pre-existing README modification and untracked
  dossier/reports were preserved. All four protected-file hashes match the
  recorded baseline.
- Fixed compiler-infrastructure failure-manifest redaction and input
  re-verification on executor failure/exception paths; added regression tests.
- Tightened KMX type validation, sparse/unnamed register handling, duplicate
  name validation, compiler-profile limits, and repeated multi-qubit operand
  validation; added regressions. Optimizer tests now model condition-stack
  snapshots and nested/explicit conditions and avoid claiming general quantum
  equivalence.
- Fixed the `python -m tools.kickmix_compiler` entry point's duplicate module
  identity problem; the CLI now passes a temporary-file compile regression.
- Final validation: the full standard-library suite passed, exit 0,
  `Ran 111 tests`; focused KMX/optimizer tests passed (19), artifact
  lifecycle/security tests passed (76), and scoring tests passed (3). AST
  validation passed for all nine Python files. Final Pylance diagnostics were
  empty for the changed production modules and tests. CLI help and
  representative temporary compilation passed.
- Targeted `git diff --check` passes for files changed during this audit.
  Checking the protected README reports its pre-existing trailing whitespace
  at line 21; it was not edited and its SHA-256 is unchanged.
- Pinned upstream Qualtran/Kickmix source was inspected, but differential
  execution remains **BLOCKED** because Kickmix/Qualtran/Bazel are unavailable.
  No dependency was installed. No official verifier/scorer, benchmark fixture,
  adapter result, or benchmark acceptance is claimed. Manifest reproducibility
  remains explicitly **LEVEL 0**.
- Verified artifact handoff now uses privately stored, content-checked
  snapshots to prevent a concurrent source writer from changing verifier input
  after verification. Temporary space scales with artifact size; no independent
  snapshot quota or isolation from malicious in-process adapters is claimed.
- The Phase 7 report's recorded baseline hash
  (`087b3aa016e438262f9390db5d7a621c9bc0bc5a913c3fe0949a3d1f9abc98c3`)
  matches the observed file hash. A different newer supplied hash was not
  present in the available task context, so that comparison remains
  **UNKNOWN** rather than evidence of a file change.

## Comprehensive audit continuation — 2026-12-11

- Baseline branch was `feat/compiler-infrastructure` at
  `05c3075317aa7984fb43619092433c933611ddb0`, tracking the same remote commit
  with no divergence. The pre-existing modified `README.md`, untracked phase
  reports, `build/`, `dist/`, egg-info, and Python cache directories were
  preserved and not staged.
- Fixed KMX wire-ID parsing so out-of-range significant digits are rejected
  before integer conversion while long leading-zero forms remain accepted.
- Bounded artifact manifest intake to 16 MiB, rejected duplicate JSON keys,
  capped JSON nesting, integer token length, artifact count, and aggregate
  text, and rejected oversized PAX bodies before the standard-library parser
  reads them.
- Added regressions for large wire IDs, leading zeros, duplicate/oversized/
  deeply nested manifests, integer and API bounds, string-escaped brackets,
  and pre-parse TAR metadata rejection.
- Focused owned-module suite on WSL2/Linux x86_64, CPython 3.12.3, uv 0.12.19:
  exit 0; `Ran 190 tests`; 176 passed, 14 skipped, zero failures/errors.
  `uv lock --check`, AST parsing of 13 Python files, and targeted
  `git diff --check` also passed.
- CI run `48879917043` passed on the base commit in all six Ubuntu/Windows ×
  Python 3.10/3.12/3.13 jobs; each ran 182 tests (Ubuntu: 14 skipped;
  Windows: 108 skipped), with lock verification and wheel/sdist builds.
  This run predates this uncommitted audit continuation.
- Official compiler, verifier, and benchmark integration remain **BLOCKED**
  on authoritative artifacts. The local subprocess lifecycle is not a
  security sandbox; detached POSIX descendants and Windows concurrent parent
  reparse-point replacement remain documented limitations.
- No commit, push, pull request, merge, or publication was performed.
