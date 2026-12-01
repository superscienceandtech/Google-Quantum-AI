# DQI Baseline Readiness

**Phase:** 3B
**Status:** READY_TO_REQUEST_APPROVAL
**Official execution:** NOT AUTHORIZED

## Baseline candidate

- File:
  `external/sample_submission/dqi.kmb`
- SHA-256:
  `959471d05a26373b4f14ca0cae2d8639ea25f18170d9f6532139aa51ccc04995`
- Integrity:
  local candidate hash matches the repository authority record.

## Verifier

- File:
  `external/verifiers/dqi/verify_submission_dqi.py`
- SHA-256:
`f14274bc0943fb9769ddb01131be6063191a15009fe1caf1d4bdd9fd25194e65`

This exact value must be used if Yousuf approves; the readiness request
does not substitute or alter the verifier file.

## Benchmark instance

Verified from
`external/verifiers/dqi/verify_submission_dqi.py`:

- Codeword length `m`: `4095`
- Syndrome count `n`: `70`
- GF degree: `12`
- Accepted values `r`: `2016`
- Maximum correctable errors: `35`
- Shots: `102400`
- Batch size: `256`
- Log2 delta:
  `-128`
- Workers:
  `1`
- Maximum timeout:
  `16 hours`

## Kickmix runtime

- Binary:
  `external/kickmix/kickmix.so`
- Kickmix version:
  `0.1`
- SHA-256:
  `c66b3216c4029e0cdfd09054306aa0feadf53ab2f50c1164e37f752874e5005e`
- Installed environment:
  `/home/yousuf/.venvs/gqai/bin/python`
- NumPy:
  `2.5.5`

## Exact proposed command

This command is based on the repository baseline approval request. It is
proposed only and has not been executed:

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

## WSL and output recovery

- Working directory:
  `/mnt/e/Main_Project_One0.01a/Google_Quantam_ai/Google-Quantum-AI`
- stdout:
  `results/raw/BASE-DQI-102400-W1.stdout.json`
- stderr:
  `results/raw/BASE-DQI-102400-W1.stderr.log`
- GNU time:
  `results/raw/BASE-DQI-102400-W1.time.txt`
- timestamps/status:
  `results/raw/BASE-DQI-102400-W1.timestamps.txt`

Output files are not present as a valid full-run result before execution.
The existing DQI run-record placeholders are zero bytes and must not be
interpreted as evidence.

## Resource and runtime risk

- Historical DQI diagnostics used up to about `3.5 GB` peak memory.
- Host memory is approximately `7.7 GiB`.
- One worker is appropriate for the inspected host.
- The 16-hour timeout is a recovery boundary, not a completion estimate.
- The repository has sufficient disk capacity for raw evidence.
- CPU and memory variability make runtime estimates unreliable.

## Stop condition

**STOP:** No official DQI baseline command was run.

Project-lead approval must explicitly confirm:

1. candidate SHA-256;
2. verifier SHA-256;
3. Kickmix SHA-256;
4. shots, batch size, log2 delta, workers, salt, and 16-hour timeout;
5. exact working directory and command;
6. output/evidence destination;
7. authorization to execute 102,400 official shots.
