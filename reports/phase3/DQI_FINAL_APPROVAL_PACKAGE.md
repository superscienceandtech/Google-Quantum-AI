# DQI Final Approval Package

**Phase:** 3C
**Branch:** `phase3/dqi-baseline-readiness`
**Readiness commit:** `44b3b363417214ab9c8d995997b1b5089f9e8961`
**Recommendation:** **READY_FOR_APPROVAL**
**Official 102,400-shot execution:** **NOT AUTHORIZED / NOT STARTED**

## 1. Independent artifact verification

The three official baseline artifacts were independently hashed and loaded or
accessed in the current repository:

| Artifact | Independent SHA-256 | Phase 3 report | Execution request / manifest | Result |
|---|---|---|---|---|
| `external/sample_submission/dqi.kmb` | `959471d05a26373b4f14ca0cae2d8639ea25f18170d9f6532139aa51ccc04995` | Match | Match | No mismatch |
| `external/verifiers/dqi/verify_submission_dqi.py` | `f14274bc0943fb9769ddb01131be6063191a15009fe1caf1d4bdd9fd25194e65` | Match | Match | No mismatch |
| `external/kickmix/kickmix.so` | `c66b3216c4029e0cdfd09054306aa0feadf53ab2f50c1164e37f752874e5005e` | Match | Manifest match | No mismatch |

No hash mismatch or silent replacement was found.

The DQI candidate loaded successfully with Kickmix:

- `num_qubits`: `1893`
- Registers: exactly the expected `S0..S69` and `E0..E4094` naming families,
  subject to structural loading verification

The exact source register contract requires 70 syndrome qubit registers named
`S0` through `S69` and 4095 MBUC classical bit registers named `E0` through
`E4094`. This structural load check did not execute the official verifier.

## 2. Exact execution command

Extracted from `reports/phase3/DQI_BASELINE_READINESS.md` and
`docs/BASELINE_EXECUTION_APPROVAL_REQUEST.md`:

```bash
set +e
{
  date --iso-8601=ns
  /usr/bin/time -v -o results/raw/BASE-DQI-102400-W1.time.txt \
    timeout --signal=TERM --kill-after=5m 16h \
    env PYTHONPATH="$PWD/external:$PWD/external/verifiers:$PWD/external/kickmix" \
    /home/yousuf/.venvs/gqai/bin/python \
      external/verifiers/dqi/verify_submission_dqi.py \
      external/sample_submission/dqi.kmb \
      --num-shots 102400 \
      --batch-size 256 \
      --log2-delta -128 \
      --max-workers 1 \
      --salt codex-dqi-full-baseline-20261119 \
      > results/raw/BASE-DQI-102400-W1.stdout.json \
      2> results/raw/BASE-DQI-102400-W1.stderr.log
  status=$?
  printf 'exit_code=%s\n' "$status"
  date --iso-8601=ns
  exit "$status"
} > results/raw/BASE-DQI-102400-W1.timestamps.txt 2>&1
```

Argument explanation:

- `--num-shots 102400`: verifier's approved DQI shot count.
- `--batch-size 256`: simulation batch size.
- `--log2-delta -128`: base-2 log of the Clopper-Pearson delta.
- `--max-workers 1`: executes the candidate and evidence run with one worker.
- `--salt codex-dqi-full-baseline-20261119`: supported verifier salt that
  participates with the candidate SHA-256 in seed derivation.
- `timeout --signal=TERM --kill-after=5m 16h`: sends `TERM` after 16 hours,
  then `KILL` five minutes later if the process remains.
- `/usr/bin/time -v -o ...`: records GNU time data, including elapsed runtime
  and peak memory.
- `set +e` and the status capture: preserve the verifier exit code instead of
  allowing an intermediate shell failure to hide it.

No unsupported benchmark option was introduced.

## 3. Environment verification

- WSL kernel:
  Linux `DESKTOP-1CEQVS7`, WSL2, x86_64
- Working directory:
  `/mnt/e/Main_Project_One0.01a/Google_Quantam_ai/Google-Quantum-AI`
- Python:
  `3.13.15`
- NumPy:
  `2.5.5`
- Kickmix:
  `0.1`
- Kickmix binary load:
  successful
- Candidate load:
  successful; candidate has `1893` qubits
- Verifier source:
  readable
- Candidate artifact:
  readable
- `/usr/bin/timeout`:
  available
- `/usr/bin/time`:
  available
- `results/raw`:
  existing and writable

Preflight output files do not exist:

- `BASE-DQI-102400-W1.time.txt`
- `BASE-DQI-102400-W1.stdout.json`
- `BASE-DQI-102400-W1.stderr.log`
- `BASE-DQI-102400-W1.timestamps.txt`

This absence is correct for an unexecuted run and prevents confusing existing
placeholder or partial files with fresh evidence.

## 4. Resource assessment

- Logical CPUs:
  `8`
- Host RAM:
  approximately `7.7 GiB`
- Available memory seen at preflight:
  approximately `4.5 GiB`
- Disk:
  approximately `86 GiB` available at `/mnt/e`
- Candidate size:
  `886,118,180` bytes
- One-worker verifier memory:
  historical bounded diagnostics peaked near `3.5 GiB`

The host has sufficient disk for raw evidence and enough RAM for the known
single-worker diagnostic envelope. It is below the larger Kaggle 30 GB worker
description and should not use parallel workers until independently tested.

Runtime remains uncertain: earlier 256-shot and 1024-shot observations show
widely varying runtime extrapolations. The 16-hour timeout is a hard safety
bound, not a promise of completion.

## 5. Reproducibility procedure

Before execution, the project lead should explicitly approve:

1. the candidate, verifier, and Kickmix hashes above;
2. the exact command and working directory;
3. the 102400/256/-128/1/16h configuration;
4. the salt;
5. the evidence destination;
6. permission to run the full baseline.

On execution, preserve:

- combined shell start/end and exit-status record;
- verifier stdout;
- verifier stderr;
- GNU time and peak RSS data;
- candidate/verifier/Kickmix hashes;
- Git branch and commit;
- Python/NumPy/Kickmix versions;
- exact command and UTC timestamps.

The verifier derives its seed from the candidate SHA-256 and fixed salt unless
an explicit seed is supplied. The proposed command does not pass `--seed`,
making the fixed salt plus candidate hash the recorded reproduction inputs.

## 6. Timeout and interruption review

- At 16 hours, `timeout` sends `TERM`.
- After five additional minutes, `timeout` sends `KILL`.
- `> stdout.json` and `2> stderr.log` create or truncate the evidence files
  before the verifier begins, so data emitted before termination remains
  available.
- GNU time writes peak memory and runtime to `-o`.
- The outer timestamp file captures shell exit status and UTC start/end.

If the timeout or process failure occurs:

- do not rerun silently;
- do not change shots or batch size;
- preserve all four paths;
- inspect exit status and peak memory;
- request a separate approval before any retry.

## 7. Unresolved discrepancies

No artifact, command, or environment discrepancy was found.

One historical distinction remains: existing DQI 102,400-shot run-record
files are present as repository names but are zero bytes and cannot prove a
run occurred. They are not treated as evidence.

## 8. Final recommendation

**READY_FOR_APPROVAL**

All three authoritative artifacts exist and independently match the readiness
report and repository manifest. The exact command is source-backed and uses
supported options. The environment can load Kickmix and the candidate, the
output directory is writable, and output/recovery paths are defined.

This recommendation authorizes preparation of project-lead approval only.
It does **not** authorize or start the 102,400-shot official baseline.
