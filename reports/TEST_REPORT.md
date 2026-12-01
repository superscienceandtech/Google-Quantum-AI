# TEST REPORT

**UTC report date:** 2026-12-02
**Branch:** `upgrade/quantum-compiler-next-generation`

## Focused typed IR suite

Command:

```text
PYTHONPATH=submission/candidates/compiler-srijon:src
/home/yousuf/.venvs/gqai/bin/python -m unittest discover
-s tests/test_quantum_compiler -v
```

Result: `14 tests passed`.

## Kickmix compiler regressions

Command:

```text
PYTHONPATH=. /home/yousuf/.venvs/gqai/bin/python -m unittest
discover -s tests -p test_kickmix_compiler.py -v
```

Result: `19 tests passed`.

## Compiler infrastructure regressions

Command:

```text
PYTHONPATH=. /home/yousuf/.venvs/gqai/bin/python -m unittest
discover -s tests -p test_compiler_infrastructure.py -v
```

Result: `91 tests passed`.

## Official benchmark runs

No official verifier or full benchmark was run in this implementation
milestone. The historical INVSQRT PASS is separately recorded and must not be
replaced or rewritten by this branch.
