# INVSQRT-P015 - C07 Controlled Integration Trial

## Executive summary

- Final disposition: **A**.
- C03 remains the default and canonical reference.
- C07 remains experimental and opt-in.

## P013/P014 integrity

- P013/P014 integrity pass: `True`.
- Shared configuration fingerprint: `d7a5b5a68ea4c973f7e541214a4c81dc42e22e8ce454bd7e524640dca487b6dc`.
- C03/C05/C06 source immutability: `True`.
- P014 disposition: `A`.
- Cross-host status: `NOT VERIFIED`.

## Integration architecture

- Existing package APIs and C03/C05/C06/C07 implementations are unchanged.
- The adapter exposes explicit `None/C03/C05/C06/C07` selection.
- `None` or `C03` resolves to C03.
- C07 has no fallback and failures remain visible.

## Correctness and compatibility

- Direct/adapter mismatches: `0`.
- Repeat mismatches: `0`.
- Invalid input passes: `6/6`.
- Compatibility pass: `True`.

## Direct versus adapter benchmark

- 3 warmups and 30 repetitions per implementation/corpus.
- Pre-bound equivalent callables and identical input objects.
- Setup/import and correctness checks outside timed intervals.

### p002_historical_387

- `C03` median `0.021016770` s (mean `0.021285788` s, IQR `0.001148394` s).
- `C05_FASTPATH` median `0.016627181` s (mean `0.016865659` s, IQR `0.000734218` s).
- `C06_INLINE_ARITHMETIC` median `0.011268285` s (mean `0.011377342` s, IQR `0.000657922` s).
- `C07_SHARED_CONFIG` median `0.010914583` s (mean `0.011083368` s, IQR `0.000422727` s).
- `ADAPTER_DEFAULT_C03` median `0.021230059` s (mean `0.021750733` s, IQR `0.001603466` s).
- `ADAPTER_EXPLICIT_C07` median `0.011210760` s (mean `0.011368313` s, IQR `0.000391724` s).

### stratified_random_4096

- `C03` median `0.230679731` s (mean `0.236436248` s, IQR `0.015706939` s).
- `C05_FASTPATH` median `0.183995333` s (mean `0.190287439` s, IQR `0.013564336` s).
- `C06_INLINE_ARITHMETIC` median `0.121814471` s (mean `0.127412029` s, IQR `0.009553355` s).
- `C07_SHARED_CONFIG` median `0.119468033` s (mean `0.122050647` s, IQR `0.007575451` s).
- `ADAPTER_DEFAULT_C03` median `0.232943273` s (mean `0.234750920` s, IQR `0.010396909` s).
- `ADAPTER_EXPLICIT_C07` median `0.124527437` s (mean `0.125585491` s, IQR `0.007304032` s).

### Dispatch and C07-vs-C06 interpretation

- `p002_historical_387`: adapter C03 median `1.296%`; adapter C07 median `2.928%` relative to direct C07; adapter C07 vs adapter C06 median `-0.739%`.
- `stratified_random_4096`: adapter C03 median `-0.391%`; adapter C07 median `0.711%` relative to direct C07; adapter C07 vs adapter C06 median `-0.184%`.

The adapter dispatch overhead is measured separately; the approximately 1% C07-vs-C06 effect remains a small same-host operational difference.

## Cross-host status

- Cross-host reproducibility: **NOT VERIFIED**.
- No second host is available.

## Limitations

- Same-host classical software timing only.
- P010 exhaustive evidence was not rerun.
- No quantum gate, qubit, or Toffoli claims.
- No production promotion or automatic fallback.

## Reproducibility commands

```bash
PYTHONPATH=src python -m pytest -q tests/test_c07_integration_adapter.py
PYTHONPATH=src python -m pytest -q tests/test_shared_arithmetic_config.py tests/test_shared_config_candidate.py tests/test_c07_reproducibility_audit.py tests/test_c07_integration_adapter.py
PYTHONPATH=src python -m pytest -q tests
python -m json.tool results/INVSQRT_015_C07_INTEGRATION_RESULTS.json
git diff --check
```

## Source and deliverable SHA-256 hashes

| Path | SHA-256 |
|---|---|
| `src/invsqrt_opt/c07_integration_adapter.py` | `3d0c7a6fbd82475355fec37bb8af6b0669449685f2fc3aa602736fdbfacca5a9` |
| `tests/test_c07_integration_adapter.py` | `84d3bb6efcecb5405f13e888339d6645b69caac078f3dc8b8d60751c11722bf2` |
| `results/INVSQRT_015_C07_INTEGRATION_RESULTS.json` | `f016e8c82e97cc9d2ec84ec04adb0c9a1bae91b267cc7798ebe7fb7b156b70dc` |

## Final disposition

**A**.
