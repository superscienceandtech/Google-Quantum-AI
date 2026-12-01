# DQI Official Baseline Execution Report

**Branch:** `phase3/dqi-baseline-readiness`
**Approval/readiness commit:** `56cc013105ba7fe5d21969e758c44b33e10bed56`
**Execution status:** **TERMINATED / NO OFFICIAL VERIFIER RESULT**
**Official correctness PASS/FAIL:** **NOT ESTABLISHED**
**Official score:** **NOT PRODUCED**
**Retry status:** **NOT AUTHORIZED; NO RETRY PERFORMED**

## Execution result

The exact one-run approved baseline was launched once. It terminated after
`8:41.80` elapsed wall-clock time with shell exit code `137` (`SIGKILL`,
signal 9). The process was not timed out by the 16-hour wrapper; the external
execution tool interrupted it after 600 seconds of wait, and the process
received SIGKILL.

No official verifier JSON was emitted. The stdout and stderr files are both
zero bytes. Therefore this run is not a successful correctness verification
and it does not contain an official score.

## Start/end timestamps

- Start:
  `2026-12-02T02:19:19,392349338+06:00`
- End:
  `2026-12-02T02:28:01,476337490+06:00`
- Recorded shell exit:
  `137`

## Runtime and memory

GNU `/usr/bin/time -v` evidence:

- Command:
  the exact approved DQI verifier invocation
- User time:
  `394.21` seconds
- System time:
  `109.66` seconds
- CPU utilization:
  `96%`
- Wall time:
  `8:41.80`
- Maximum resident set size:
  `6,620,916 KB`
  (approximately `6.31 GiB`)
- Swaps:
  `0`
- Exit status:
  `0` is printed inside GNU time's own process status section, while the outer
  shell evidence records `137`

The `Exit status: 0` line in GNU time is not an official verifier PASS and
does not supersede the outer shell exit `137`, because the verifier stdout
is empty and the timestamp record shows signal 9.

## Artifact provenance

| Artifact | SHA-256 | Result |
|---|---|---|
| `external/sample_submission/dqi.kmb` | `959471d05a26373b4f14ca0cae2d8639ea25f18170d9f6532139aa51ccc04995` | Unchanged |
| `external/verifiers/dqi/verify_submission_dqi.py` | `f14274bc0943fb9769ddb01131be6063191a15009fe1caf1d4bdd9fd25194e65` | Unchanged |
| `external/kickmix/kickmix.so` | `c66b3216c4029e0cdfd09054306aa0feadf53ab2f50c1164e37f752874e5005e` | Unchanged |

## Exact configuration

- Shots:
  `102400`
- Batch size:
  `256`
- Log2 delta:
  `-128`
- Workers:
  `1`
- Timeout:
  `16h`
- Salt:
  `codex-dqi-full-baseline-20261119`
- Python:
  `3.13.15`
- NumPy:
  `2.5.5`
- Kickmix:
  `0.1`

## Raw evidence files

| File | Size | SHA-256 |
|---|---:|---|
| `results/raw/BASE-DQI-102400-W1.pre-execution.json` | `699` bytes | `336050b1e6d346b9459bc1c7bc92e778e0cf6f0c2ed1d34d6c2298f82386bdd1` |
| `results/raw/BASE-DQI-102400-W1.time.txt` | `1295` bytes | `5c261809b34324ef1a22001977980295cd77fa6cdb5a0b6c7dda3fc169257c0f` |
| `results/raw/BASE-DQI-102400-W1.stdout.json` | `0` bytes | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `results/raw/BASE-DQI-102400-W1.stderr.log` | `0` bytes | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `results/raw/BASE-DQI-102400-W1.timestamps.txt` | `86` bytes | `b1b71a270f150787bc5c35d064d34406bbf0f7d94f07de2278c8aaad4d65e059` |

The stderr row originally showed the correctly approved filename. No filename
correction was made to stderr evidence. The exact output path was
`results/raw/BASE-DQI-102400-W1.stderr.log`.

## Failure interpretation

This execution did not reach a verifier score or acceptance decision. It
provides evidence of process interruption and host resource use, but it does
not establish benchmark correctness, a score, or a PASS/FAIL verifier result.

No automatic retry was performed. Candidate 002 and every additional official
DQI run remain prohibited without separate written approval.
