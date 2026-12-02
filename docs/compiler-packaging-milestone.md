# Compiler Package and Environment

## Scope

This document covers the local Python packaging and compiler-infrastructure
slice only. It does not claim official Kickmix/KMB compatibility, verifier or
scorer integration, benchmark execution, semantic correctness for competition
candidates, or competition readiness.

## Package layout and public imports

The installable project is `invsqrt-opt`. The public compiler API is exposed
from `quantum_compiler`; callers should import from that package rather than
relying on a repository-root `PYTHONPATH`:

```python
from quantum_compiler import Circuit, parse_kmx, serialize_kmx
```

The `quantum_compiler` KMX adapter still uses the existing
`tools.kickmix_compiler` implementation. Setuptools therefore includes the
root-level `tools` namespace and its modules in both distributions. This is a
packaged compatibility dependency, not the preferred public import path.
`invsqrt_opt` is also included in the distributions.

The wheel test builds both wheel and source distribution, checks their package
contents and wheel metadata, installs the wheel into a separate virtual
environment, and imports the public API with Python isolated mode (`-I`) and
without the checkout on `PYTHONPATH`.

## Locked environment

The runtime packages use only the Python standard library. The optional `test`
extra pins the build/test tools; `uv.lock` resolves and hashes those packages
and their transitive dependencies for supported Python/platform markers.

| Purpose | Package | Version |
|---|---|---:|
| PEP 517 build backend | setuptools | 84.2.1 |
| Distribution builder | build | 1.6.1 |
| Test runner | pytest | 9.1.1 |
| Lock and environment manager | uv | 0.12.19 |

Use Python 3.10 or newer (`requires-python = ">=3.10"`). The validation below
was performed on Python 3.12 only; other supported Python versions have not
been verified in this milestone.

Install the pinned environment manager using the OS package manager or a
dedicated tooling virtual environment, then synchronize from the repository
root:

```text
uv sync --locked --extra test
```

Build both distributions using the backend already installed from the lock:

```text
uv run --locked --extra test -- python -m build --no-isolation --wheel --sdist
```

Run the focused cross-platform regression suite:

```text
uv run --locked --extra test -- python -m pytest -q tests/test_artifact_intake.py tests/test_kickmix_compiler.py tests/test_packaging.py
```

`uv.lock` is the authoritative resolved dependency record. The system/venv
pip versions below are recorded for the tested environments; pip itself is
not a project runtime dependency.

## Platform behavior and security limits

KMX input opening retains the POSIX `O_NOFOLLOW` descriptor-based path on
supported POSIX systems. Platforms without that primitive fail closed.
Windows uses `CreateFileW` with `FILE_FLAG_OPEN_REPARSE_POINT`, rejects a
reparse-point final component and non-disk/directory handles, and retains the
opened handle through validation and reading. The handle is opened without
write/delete sharing, preventing other handles from changing or replacing
that file while it is being read. This is a Windows-specific implementation,
not a claim that Windows has POSIX-equivalent `O_NOFOLLOW` semantics.

Output publication remains exclusive: content is written and flushed to a
temporary file in the destination directory, then linked to the requested
name so an existing output is not overwritten. POSIX additionally syncs the
directory. Windows does not attempt POSIX directory `fsync`; it flushes the
file but cannot claim equivalent crash durability for directory metadata.
These operations are not a complete security sandbox and do not validate
competition artifacts or their publishers.

The broader acquisition and artifact-handoff code uses path resolution and
symlink checks before opening files; this milestone did not convert those
flows to descriptor-anchored traversal. They do not claim protection against
a concurrent writer replacing staging path components, particularly on
Windows. ZIP/TAR member-count limits are checked after the archive library has
parsed member metadata, so those limits are not a strict peak-memory bound.

The Kaggle acquisition adapter still uses `subprocess.run(capture_output=True)`
for download and version commands. Download output is not returned, but the
result records whether stdout/stderr were non-empty. Captured process output
is unbounded in memory. It was inspected but not changed here: replacing the
capture behavior changes those result flags, while a bounded drain would
require changing subprocess lifecycle handling and its tests. The adapter
continues to use `shell=False` and timeouts; neither is a complete process
isolation boundary.

The lock pins package versions and hashes, but no external vulnerability
advisory database was queried. A resolved lock is not a claim that every
dependency is free of known or future vulnerabilities.

## Local validation record

| Platform | Python | pip | uv | setuptools | build | pytest | Focused result |
|---|---:|---:|---:|---:|---:|---:|---|
| Windows 11 `10.0.26300`, x86_64 | 3.12.10 | 25.0.1 | 0.12.19 | 84.2.1 | 1.6.1 | 9.1.1 | 34 passed, 1 platform skip, 12 subtests passed |
| Ubuntu 24.04 LTS under WSL2, x86_64 | 3.12.3 | 24.0 | 0.12.19 | 84.2.1 | 1.6.1 | 9.1.1 | 34 passed, 1 platform skip, 12 subtests passed |

On each platform the focused command above exited with status 0. The Windows
skip is the POSIX directory-sync failure-injection test; the Linux skip is the
Windows publication test. The tests exercise artifact tracking, KMX parsing
and CLI behavior, platform-specific file handling, wheel/sdist construction,
package metadata, and isolated wheel imports. No pytest warnings were emitted.

The complete repository suite was not completed; an initial run was halted at
19% rather than risk retrying the previously SIGKILL-terminated DQI workload
without authorization. This focused result is local engineering validation
only.
Official verifier/scorer results and actual Kaggle competition results remain
unavailable and unclaimed.
