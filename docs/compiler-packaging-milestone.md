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
where those APIs are unavailable. Windows CI therefore validates package
installation, KMX behavior, and supported filesystem paths but does not claim
Windows process-tree containment.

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
controls are not a process or memory sandbox. Filesystem file opens reject a
symlink final component with `O_NOFOLLOW` where available; parent-directory
components are not walked relative to a pinned root descriptor, so concurrent
replacement of those components is not fully prevented. On platforms without
`O_NOFOLLOW`, even final-component replacement can race the pre-open check.
Windows reparse-point behavior is not equivalent to POSIX descriptor-relative
operations.

The compiler subprocess implementation currently requires POSIX process-group
support. It captures at most 16 MiB of protocol stdout and 256 KiB of stderr,
enforces a wall-clock timeout, and terminates/reaps the managed POSIX process
group. A detached process can outlive that group. The implementation does not
provide CPU, memory, filesystem, or network isolation. Windows process-tree
termination is not implemented or validated. Packaging and local tests do not
establish official benchmark or compiler compatibility.
