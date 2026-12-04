# Compiler Packaging and Reproducible Environment

This package provides local compiler infrastructure only. It does not claim
official KMB/Kickmix compatibility or official verifier/scorer acceptance.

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
competition credentials. The compiler process-group lifecycle tests require
POSIX process groups and descriptor-relative filesystem APIs; they are skipped
where those APIs are unavailable. Run `47376653832` on HEAD
`8a627296fecd40a38f20f4879dc25eb9b884c8c8` failed the Windows test jobs; that
run predates the current uncommitted Windows changes and does not validate
them. Current local Windows evidence and its limits are recorded below.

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
and byte limits. ZIP metadata preflight uses Python's internal end-record
reader; if that capability is unavailable, ZIP inspection fails closed. These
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
members. Archive paths and duplicate/colliding names are validated, archive
metadata and decompressed-byte counts are bounded, and archive symlink,
hard-link, and special-file entries are rejected. Filesystem artifact intake
is not race-free confinement: the initial `lstat`/path-resolution checks do
not pin parent directories, and a parent component can be replaced before a
later open. On POSIX, `O_NOFOLLOW` protects the final component where
available, but does not anchor parents. On Windows, the implementation does
not use an opened handle with `FILE_FLAG_OPEN_REPARSE_POINT` for artifact
intake; reparse-point replacement behavior is unverified and final-component
checks can race the open. Treat the artifact root as trusted against concurrent
hostile mutation. A stronger cross-platform guarantee requires descriptor-
relative or handle-relative traversal and native Windows regression testing;
no such guarantee is made here.

Local validation on Windows 11 / CPython 3.12.10 passed the combined KMX and
artifact-handoff suites (58 tests, nine platform-specific skips); a broader
non-packaging run on CPython 3.14.7 passed 167 tests with 104
platform-specific skips.
Windows final-input and parent-symlink reparse checks passed, but these local
runs do not cover the complete repository Windows Python 3.10/3.12/3.13 CI
matrix or prove race resistance. Windows process-tree termination is not
implemented or validated. The locked full suite and packaging build were run
under CPython 3.12.3 on WSL2; the native Windows package-build test was not
run because no Windows `uv` executable was available.

The compiler subprocess implementation currently requires POSIX process-group
support. It captures at most 16 MiB of protocol stdout and 256 KiB of stderr,
enforces a wall-clock timeout, and terminates/reaps the managed POSIX process
group. A detached process can outlive that group. The implementation does not
provide CPU, memory, filesystem, or network isolation. Windows process-tree
termination is not implemented or validated. Packaging and local tests do not
establish official benchmark or compiler compatibility.
