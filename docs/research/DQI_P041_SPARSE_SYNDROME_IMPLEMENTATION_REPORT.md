# DQI-P041 — Sparse Syndrome Construction Implementation

## 1. Scope and repository state

P041 implements a separate classical sparse-input candidate for DQI syndrome
construction. The existing dense `compute_dqi_syndrome` implementation is
unchanged. This work does not implement a quantum circuit or authorize quantum
work.

| Item | Before implementation | After implementation |
|---|---|---|
| Repository | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` | Same |
| Branch | `feat/dqi-decoder` | `feat/dqi-decoder` |
| HEAD | `39bc592b3c0c8bd12f704a0053a6e66629bdeb5a` | Same |
| Staged changes | None | None |
| Pre-existing tracked modification | `docs/research/DQI_P034B_EEA_SOURCE_REFINEMENT_PROOF.md` | Preserved |
| Pre-existing untracked paths | Cache directories, `src/invsqrt_opt/`, and `tests/dqi_decoder/test_p035_supplemental_eea_traces.py` | Preserved |

Created:

- `tests/dqi_decoder/test_sparse_syndrome.py`
- `docs/research/DQI_P041_SPARSE_SYNDROME_IMPLEMENTATION_REPORT.md`

Modified:

- `src/dqi_decoder/syndrome.py` — added the sparse API after the existing
  dense function.
- `src/dqi_decoder/__init__.py` — exported the new API.

No P002/P003/P004/P008/P025/P033/P034/P040 evidence was modified. No
dependency was added. Nothing was staged, committed, pushed, or deleted.

## 2. Baseline API and behavior

`compute_dqi_syndrome(error_symbols)` remains unchanged. It accepts a
4095-element sequence of field elements and returns 70 syndromes. It evaluates
each syndrome using Horner's method over the full vector, using the
GF(2^12) implementation in `field.py`.

The source convention is:

```text
s_i = sum(j=0..4094) e_j * alpha^((i + 1) * j), i=0..69
```

Field elements use the existing polynomial basis and modulus `0x1053`.
Dense-input length and element validation behavior are unchanged.

The P040 pre-change `syndrome.py` SHA-256 was
`418a48dd94ff7e6a8abcd3bc6d9ce1969dadcead43dad2656f722713a098cfde`.
The post-change source SHA-256 is
`f7ecc524c70156f4c364e3769aa24e8407831d0bb79be6969b9cdaf244d0ddb7`;
the new test module SHA-256 is
`135f09300c2cb08f13a0a3cf8f38a7ce9bf18ca7dc0c12eb9c1c6069e2a4c45f`.
The baseline digest identifies the pre-change worktree file captured in P040,
not an official artifact.

## 3. Sparse API contract

```python
compute_dqi_syndrome_sparse(
    nonzero_symbols: Sequence[Sequence[int]],
) -> tuple[int, ...]
```

The public function is also exported from `dqi_decoder`.

- Each entry is a two-element `(position, value)` sequence.
- Positions must be built-in integers in `0..4094`; booleans are rejected.
- Duplicate positions are rejected, including when a duplicate has value zero.
- Values use the existing `validate_element` rules. Zero is valid and
  contributes nothing.
- Empty input represents the all-zero vector and returns a 70-element zero
  tuple. This differs from the dense API, which requires exactly 4095 values.
- The outer input and entry sequences are not mutated.
- Entry order does not affect the mathematical output.
- Strings/bytes are not accepted as outer inputs or entries; malformed entries
  raise `TypeError`. Invalid position ranges and field-element ranges raise
  `ValueError`.

The sparse API is a separate interface; it does not change dense input
semantics or define official verifier serialization.

## 4. Algorithm

For each validated nonzero entry `(j, e_j)`, compute `p_j = alpha^j` using
the existing `field.power`. The field implementation defines exponentiation
for nonnegative integer exponents by binary exponentiation, so position zero
correctly yields `p_0 = 1`.

Initialize the contribution as `e_j * p_j`. For syndrome index `i`, add the
current contribution into `s_i`, then multiply the contribution by `p_j` to
advance it, except after the final syndrome. Thus the contributions are
`e_j p_j`, `e_j p_j^2`, ..., `e_j p_j^70`, matching
`e_j * alpha^((i+1)j)` for output index `i`. This preserves the required
`i+1` exponent offset and does not use `alpha^(ij)`.

All field multiplication and addition use `field.py`; no second field
implementation was introduced. Accumulation is deterministic field addition.

## 5. Source-level operation counts

Let `k` be the number of supplied entries and `w` the number with nonzero
values. Validation and duplicate detection are `O(k)` time and `O(k)` storage.
The output uses 70 field elements.

For each nonzero value, the sparse routine performs:

- 70 field additions;
- 70 recurrence/contribution field multiplications;
- one power-generation call for `alpha^j`.

Under the current binary-exponentiation implementation, the power-generation
multiplication-call count for positive `j` is
`popcount(j) + bit_length(j) - 1`; it is zero for `j=0`. Total sparse field
operation calls are therefore:

```text
add calls:       70w
multiply calls:  70w + sum(power-multiply-count(j) for nonzero entries)
```

Zero-valued entries are validated and checked for duplicates but skipped for
field arithmetic. Excluding validation and duplicate bookkeeping, the
arithmetic-call complexity is `O(70w + w log 4095)`.

The dense source performs 70 × 4095 = 286,650 Horner field-multiplication
calls and 286,650 field-addition calls, plus power-generation work for its 70
evaluation points. These are source-level call counts, not measured runtime,
hardware instruction counts, or bit-operation estimates. The sparse routine
does not establish a performance win: at high density its per-position power
generation and validation may offset any benefit. No timing or profiling was
performed.

## 6. Correctness and regression evidence

Every valid sparse differential case constructs a 4095-element dense vector
and requires exact equality among:

1. the unchanged production `compute_dqi_syndrome`;
2. `compute_dqi_syndrome_sparse`;
3. P033's independent `_ref_syndrome` oracle, which uses independent
   carryless-polynomial arithmetic.

Cases include empty input, positions 0 and 4094, multiple entries including a
zero-valued entry, support weights 1, 2, 35, 256, 2048, and the maximum 4095
unique positions; deterministic repeated calls and input-order invariance;
invalid positions and values; booleans; duplicates; malformed pairs; and
invalid outer inputs. Tests assert input preservation.

| Command | Result |
|---|---|
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_sparse_syndrome` | 10 tests passed; 0 failures, errors, or skips; 12.497 s |
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_syndrome` | 5 tests passed; 0 failures, errors, or skips; 2.280 s |
| `PYTHONPATH=src:tests/dqi_decoder python -m unittest test_p033_production_field_validation` | 6 tests passed; 0 failures, errors, or skips; 40.527 s |
| `PYTHONPATH=src python -m unittest discover -s tests/dqi_decoder -p 'test_*.py'` | 204 tests passed; 0 failures, errors, or skips; 209.666 s |

The complete DQI decoder regression run was performed after the final source
and test changes. The individual existing syndrome and P033 commands were
also run and passed; the later final change was limited to the sparse
parameter annotation and list-of-lists input-preservation test. These finite
tests are evidence for the tested cases, not a universal mathematical proof.

The worktree uses CRLF line endings for the existing Python source files.
Whitespace validation passed with:

```text
git -c core.whitespace=cr-at-eol diff --check
```

## 7. Known limitations

- No performance benchmark or profiling was authorized or performed; no
  speedup or density crossover is established.
- The API accepts a `Sequence`, not a one-shot iterator.
- Duplicate positions are rejected rather than combined.
- Zero-valued entries are accepted but skipped after validation.
- No hybrid sparse/dense dispatch threshold is implemented.
- P033's oracle and test suite provide finite independent differential
  evidence only.
- This is a classical implementation. No quantum circuit, quantum resource
  measurement, official DQI score, or competition-readiness claim was
  produced.
