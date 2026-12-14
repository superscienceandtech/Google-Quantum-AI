# Compiler Packaging and Reproducible Environment

This package provides local compiler infrastructure only. It does not claim
official KMB/Kickmix compatibility or official verifier/scorer acceptance.

**Current verification note (2026-12-11):** CI run `48879917043` passed on
base commit `05c3075317aa7984fb43619092433c933611ddb0`. Its results predate the
uncommitted audit changes in the current worktree; those changes have not run
in CI.

## Package layout

The distribution is named `invsqrt-opt`. The public local compiler imports are:

```python
from quantum_compiler import Circuit, parse_kmx, serialize_kmx
```

`quantum_compiler` is a regular package initialized by
`src/quantum_compiler/__init__.py`. Its supported API is exported from the
package root; a `quantum_compiler.kmx` submodule is not part of this contract.
Setuptools includes both `quantum_compiler` and the existing `tools` namespace.
The public package delegates KMX parsing and serialization to
`tools.kickmix_compiler`, which remains the authoritative local implementation
for this branch.

## Environment

Use Python 3.10 or newer. Synchronize the pinned test environment from the
repository root with:

```text
uv sync --locked --extra test
```

Build distributions with:

```text
uv run --locked --extra test -- python -m build --wheel --sdist
```

Run the focused suite with:

```text
uv run --locked --extra test -- python -m unittest tests.test_packaging tests.test_kickmix_compiler tests.test_compiler_infrastructure tests.test_artifact_handoff -v
```

Run the complete local suite with:

```text
uv run --locked --extra test -- python -m unittest discover -s tests -v
```

Continuous integration uses the lockfile on Ubuntu and Windows with Python
3.10, 3.12, and 3.13. Its test job avoids benchmark workloads and requires no
competition credentials. The current base commit's run `48879917043` passed
lock verification, tests, and wheel/sdist builds in all six jobs. Each job ran
182 tests; Ubuntu reported 14 skips and Windows 108 skips because
platform-specific tests are not applicable there. This is evidence for the
base commit only, not for uncommitted changes in this audit.

The lockfile is the source of truth for pinned build and test dependencies.
No runtime dependency outside the Python standard library is currently
declared.

## Platform and security limits

The installed-wheel test runs isolated from the checkout and asserts that both
the public package and its `tools.kickmix_compiler` provider resolve inside the
installed environment. Wheel and sdist tests also check that the corresponding
modules were included.

Artifact inspection applies default limits to compressed archive bytes,
member count, individual and total uncompressed bytes, and ZIP central-
directory metadata before loading archive members (256 MiB archive size,
100,000 members, 512 MiB per file, 1 GiB total, and 16 MiB ZIP metadata by
default). TAR members are traversed incrementally and bounded by the member
and byte limits. Cumulative padded PAX extension-body bytes are checked against
the metadata limit before the standard-library PAX parser reads them; the
subsequent TAR metadata estimate is post-parse and neither limit bounds total
Python heap usage. ZIP metadata preflight uses Python's internal end-record
reader; if that capability is unavailable, ZIP inspection fails closed. These
controls now include EOCD archive-comment bytes in the preflight metadata
accounting. KMX `Z_POW` exponent text is separately bounded to 1024 characters
before decimal parsing.
controls are not a process or memory sandbox. For the KMX CLI, POSIX input and
output paths are traversed component-by-component relative to open directory
descriptors using `O_NOFOLLOW` and `O_DIRECTORY`; parent symlinks are
rejected, and directory renames after opening do not redirect operations to a
replacement directory. POSIX platforms lacking these APIs fail closed. The
walk does not establish a trusted root identity: replacing a component with
another ordinary directory before it is opened can change which directory is
resolved. On Windows,
the final input handle is opened with `FILE_FLAG_OPEN_REPARSE_POINT` and
reparse points are rejected, but parent components are resolved through the
ordinary path namespace and are not anchored to directory handles. Static
parent junction/reparse components are prechecked and rejected, but concurrent
parent-component replacement is therefore not ruled out on Windows. Failure
to inspect a Windows parent component is an error (fail closed), not evidence
that the component is safe.

KMX output publication uses a same-directory temporary file, file `fsync`,
and exclusive hard-link publication. POSIX additionally fsyncs the containing
directory after publication where the required descriptor APIs are available.
If that sync fails, the output may already be visible and the CLI reports
publication uncertainty; atomic visibility and crash durability are distinct.
Windows does not perform equivalent directory-entry synchronization, so
equivalent POSIX/Windows crash durability is not claimed. Hard-link and fsync
semantics also depend on the filesystem. These mechanisms do not provide
complete race protection against an actor able to mutate entries inside the
opened output directory, nor do they constitute a sandbox.

The artifact handoff utilities are read-only and do not extract archive
members. Archive paths and duplicate/colliding names are validated, ZIP
central-directory metadata, TAR/PAX extension-body bytes, and decompressed-byte
counts are bounded, and archive symlink, hard-link, and special-file entries
are rejected. Manifest CLI input is limited to 16 MiB; duplicate JSON keys are
rejected, JSON nesting is capped at depth 3 before decoding, and in-memory
validation limits artifact records to 100,000 and aggregate text to 16 MiB.
JSON integers longer than 19 digits are rejected. These are local defensive
limits, not official manifest-schema limits. POSIX artifact and manifest
intake now walks directory components with `O_NOFOLLOW`/`O_DIRECTORY`
descriptor-relative opens;
component replacement is rejected and the final component is opened no-follow.
This is stronger than the earlier resolve/reopen flow but is not a trusted-root
guarantee against every ordinary-directory replacement before a component is
opened. On Windows, artifact files use `CreateFileW` with
`FILE_FLAG_OPEN_REPARSE_POINT`, handle attribute inspection, and static parent
reparse checks; concurrent parent replacement remains possible and native
reparse behavior is not race-free. Treat artifact roots as trusted against
concurrent hostile mutation unless a broader handle-relative implementation is
adopted.

Historical local validation on Windows 11 / CPython 3.12.10 passed the
combined KMX and artifact-handoff suites (58 tests, nine platform-specific
skips). Native
Windows 3.12 Job Object and timeout tests have passed directly. A broader
non-packaging run on CPython 3.14.7 passed 167 tests with 104
platform-specific skips. Windows final-input and parent-symlink reparse checks
passed, but these local runs do not prove race resistance. Earlier WSL2 /
CPython 3.12.3 validation passed 182 tests with 14 skips. The current audit's
local WSL2 run passed 190 tests with 14 skips. The native Windows Python
3.10/3.12/3.13 matrix is verified for base commit `05c3075` by CI run
`48879917043`; current uncommitted audit changes have not been run on Windows.

The compiler subprocess implementation captures at most 16 MiB of protocol
stdout and 256 KiB of stderr and enforces a wall-clock timeout. POSIX uses a
managed process group; a detached process can outlive that group. Windows uses
`WindowsProcessJobBackend` to assign the direct child to a KILL_ON_JOB_CLOSE
Job Object after creating the child suspended. It resumes the primary thread
only after successful assignment, sends a CTRL_BREAK_EVENT grace signal,
terminates the job if needed, closes the job handle, and reaps the direct child.
Native Windows 3.12 testing has validated suspended assignment, normal
completion, repeated execution, direct launch/cleanup, attached descendants,
and descendants spawned immediately by the child. The launch flags omit
`CREATE_BREAKAWAY_FROM_JOB`. Windows CI run `47416057929` reported
`[WinError 87]` while that flag was present, but later Windows Python 3.10
matrix run `48872645841` isolated the failure to an explicitly empty
environment mapping; the same launch settings succeeded with inherited
environment, and varying flags, working directory, pipes, or handle
inheritance did not resolve it. The Windows backend now adds only the parent's
`SystemRoot` when the configured environment omits it, without inheriting the
rest of the parent environment. Native Windows verification of this
environment correction passed its focused native launch checks in run
`48874459670`, but the complete Windows Python 3.10 job still failed: that
runtime lacks `os.set_blocking`, and timeout tests raised `AttributeError`
after child creation. The executor now falls back to blocking pipe workers
when that API is absent; CI runs `48876662103` and `48879478634` verified the
fallback and passed the complete six-job test/build matrix.
Assignment or termination failures are diagnosed and do not become successful
fallback cleanup. The implementation does not provide CPU, memory, filesystem,
or network isolation, and Windows does not provide the POSIX
descriptor-relative guarantees described above. Packaging and local tests do
not establish official benchmark or compiler compatibility.
