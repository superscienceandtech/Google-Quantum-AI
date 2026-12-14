# Compiler Infrastructure Dependency Inventory

- **Updated:** 2026-12-11
- **Current package and environment workflow:** see
  [compiler-packaging-milestone.md](compiler-packaging-milestone.md).

## Project-owned code

The `invsqrt-opt` distribution is configured in `pyproject.toml` and pinned
through `uv.lock`. It declares Python `>=3.10` and no third-party runtime
dependencies. Local infrastructure and the KMX parser use the Python standard
library plus project-owned `tools` modules.

| Dependency | Use | Version status |
|---|---|---|
| Python standard library | KMX parsing, optimization, artifact integrity and inspection, compiler-neutral execution, and score aggregation. | Runtime dependency; no third-party runtime package is declared. |
| `setuptools==84.2.1` | PEP 517 build backend. | Exact build-system pin in `pyproject.toml`; also present in the locked test extra. |
| `build==1.6.1` | Wheel and sdist validation. | Exact optional test dependency in `pyproject.toml` and `uv.lock`. |
| `pytest==9.1.1` | Optional developer test runner/configuration. | Exact optional test dependency; current CI invokes `unittest`, and the repository tests use `unittest`. |

`requires-python = ">=3.10"` declares the minimum, not a maximum. CI tests
Ubuntu and Windows with Python 3.10, 3.12, and 3.13. Python 3.11 and platforms
other than those CI runners are not certified by that matrix. The locked
environment is checked with `uv lock --check`; setup and build commands are
documented in the linked packaging guide.

The local Python modules import standard-library modules and the project's
own packages. The upstream Kickmix/Qualtran toolchain below is not a runtime
dependency of this distribution.

## Upstream-only dependencies

The following requirements refer to `quantumlib/Qualtran` at immutable commit
`f559b12af459e7e97e6c6c382434431c03b903c9`, as recorded in the
[Kickmix dossier](kickmix-interface-benchmark-contract-dossier.md). They are
not dependencies of the current committed project:

| Upstream item | Pinned/documented evidence | Current project classification |
|---|---|---|
| Bazel | `.bazelversion` selects 7.2.0; upstream CI uses Bazelisk 1.x. | **UPSTREAM-ONLY**, unavailable locally; not project-required. |
| C++ compiler | Kickmix BUILD uses C++20 and `-march=native`; no minimum compiler release is identified in the dossier. | **UPSTREAM-ONLY / UNVERIFIED COMPATIBILITY**; g++ 13.3.0 is present, but no upstream build was run. |
| pybind11 | Upstream package build pins 2.12.0; Bazel metadata also references `pybind11_bazel` 2.11.1. | **UPSTREAM-ONLY**, not installed locally; not required by local Python code. |
| NumPy | Declared as Kickmix wheel runtime dependency without a version pin in the cited BUILD metadata. | **UPSTREAM-ONLY**; not imported by the local checker or tests. |
| pytest | Listed in upstream Kickmix development/wheel-test instructions; also pinned in the local test extra. | **DEVELOPMENT TOOL** locally and upstream; the current local suite invokes `unittest`. |
| GoogleTest | Upstream module metadata pins 1.14.0 for C++ tests. | **UPSTREAM-ONLY**, not a project dependency. |
| setuptools / wheel | Upstream Kickmix Python package build requirements. | **UPSTREAM-ONLY**, not required to run the local checker/tests. |

Exact source locations, upstream command examples, and compatibility caveats
are recorded in the pinned-source dossier. Upstream commands have not been
executed here; their presence does not establish a project build contract.

## Public package-registry observation

The public [PyPI `kickmix` release metadata](https://pypi.org/project/kickmix/)
reports version `1.0.0`, author `Qualtran Developers`, homepage
`quantumlib/Qualtran`, and runtime requirement `numpy`; files were uploaded
2026-10-27. PyPI lists a CPython 3.12 manylinux x86_64 wheel with registry
SHA-256 `cc26abcd5efa5e72f373148d5cca2ffa43e158a724e94c213b97622f23c6241a`.
The wheel was not downloaded or installed, so its bytes were not independently
verified here. The release-to-Git-commit mapping was not established. This is
**VERIFIED UPSTREAM registry metadata**, not an official competition compiler,
verifier, or project dependency.

## Local tool availability

Observed for this audit on 2026-12-11: WSL2 Linux x86_64, CPython 3.12.3,
and uv 0.12.19. These describe the local validation environment, not the
supported platform matrix. Tools present on the host are not automatically
project dependencies.

## Dependency policy and blockers

- Do not add Qualtran/Kickmix as a runtime dependency merely because the
  competition paper or upstream docs reference it.
- The local package build and test dependencies are pinned; do not describe
  those pins as a compiler toolchain or official integration.
- Before benchmark dependencies or optional datasets are added, obtain the
  official verifier and data contracts from the competition owners.

An official compiler, verifier, and benchmark integration dependency set
remains **BLOCKED** pending authoritative owner artifacts. The local package
does not claim to implement those interfaces.
