# DQI-P047 - Cross-Host Sparse Syndrome Benchmark Availability Blocker

## 1. Executive summary

P047 cannot perform cross-host validation because no genuinely distinct
physical host is accessible from this environment.

The available execution environment is a WSL2 instance on one physical
AMD Ryzen 5 5500H machine. It has no configured SSH host, known host, remote
execution endpoint, or other verified second-host access.

No cross-host benchmark, raw P047 timing JSON, P047 benchmark harness, or
cross-host performance claim is produced. P045 evidence remains preserved
without modification.

## 2. Repository identity and Git state

| Item | State |
|---|---|
| Repository root | `/mnt/d/PROJECT/Quantum_AI/Google-Quantum-AI` |
| Branch | `feat/dqi-decoder` |
| HEAD | `39bc592b3c0c8bd12f704a0053a6e66629bdeb5a` |
| Latest commit | `feat(dqi): complete decoder integration and EEA assurance reports` |
| Staged changes | None |

Pre-existing tracked modifications remain:

- `docs/research/DQI_P034B_EEA_SOURCE_REFINEMENT_PROOF.md`
- `src/dqi_decoder/__init__.py`
- `src/dqi_decoder/syndrome.py`

Existing P041-P045 reports, raw files, harnesses, caches, tests, and
`src/invsqrt_opt/` remain unmodified and untracked or modified as observed
before P047.

## 3. P045 historical evidence

P045 used five fresh Python processes on the same WSL2 host. P046 reconciled
the P045 report and raw results. P045 contains:

- 5 sessions
- 28 support weights
- 16,800 raw timing samples
- 30 repetitions per method, weight, and session
- 3 warm-up repetitions
- 20,000 hierarchical paired resamples
- Fixed bootstrap seed `46041`
- 2% practical-effect threshold

P045 identifies the possible crossover region as approximately 3152-3224.
P045 does not establish cross-host generalizability.

## 4. Physical host availability gate

The local host is identified as WSL2:

| Item | Observed value |
|---|---|
| Hostname | `DESKTOP-BDLQUHG` |
| Execution environment | Microsoft WSL2, full virtualization reported |
| OS | Ubuntu 26.04.1 LTS, Resolute Raccoon |
| Kernel | Linux 6.18.33.2-microsoft-standard-WSL2 |
| Architecture | x86_64 |
| CPU | AMD Ryzen 5 5500H with Radeon Graphics |
| Logical processors | 8 |
| Physical cores | 4 cores as reported by `lscpu` |
| Threads per core | 2 |
| Socket count | 1 |
| RAM | 10,351,149,056 bytes |
| Python | CPython 3.14.4, GCC 15.2.0 |
| NumPy | 2.3.5 |

The host machine identity is not guessed. The Linux machine ID is
`50362a90045a4ac086283e4246e3226c`; its SHA-256 fingerprint is
`a019a88cadd6b5d81e83194815c0b1076bd93181982cbc9790e54b1cbf9f146e`.
No DMI product name was exposed in this WSL2 environment.

No separate physical-host execution mechanism was found:

- No `~/.ssh/config` entries.
- No known-host inventory.
- `/usr/bin/ssh`, `/usr/bin/scp`, and `gh` are installed.
- No remote hostname or credentials were supplied.
- No cloud, runner, container, VM, or remote-session metadata establishes a
  second physical machine.

A container, VM, SSH shell, or new terminal on this same machine would not
satisfy the physical-host gate.

## 5. Stop condition outcome

P047 is blocked before benchmark harness creation and timing.

Required to continue:

1. Verifiable access to a distinct physical host.
2. Repository checkout or synchronized source at the same Git HEAD.
3. Permission to execute the P045/P047 benchmark and tests.
4. Recorded OS, CPU, memory, Python, dependency, and host-fingerprint metadata.
5. Exact P045 benchmark source hash across hosts.

It is not valid to run the P045/P046 workload again in this environment and
label it as cross-host evidence.

## 6. Correctness and cross-host decision

No P047 correctness tests or timing sessions ran. No P047 crossover result
exists.

Recommendation under P047:

**B. Cross-host evidence is unavailable; additional physical hosts or sessions
are required.**

This is a blocker classification, not evidence that the crossover is
inconsistent or stable.

## 7. Artifact status

Created for P047:

- `docs/research/DQI_P047_CROSS_HOST_BENCHMARK_REPORT.md`

Not created:

- `benchmarks/dqi_decoder/benchmark_p047_cross_host.py`
- `benchmarks/dqi_decoder/results/P047_RAW_RESULTS.json`

No P047 timing, workload, or analysis artifact was fabricated.

## 8. Historical artifact SHA-256 manifest

| Artifact | SHA-256 |
|---|---|
| P041 syndrome | `f7ecc524c70156f4c364e3769aa24e8407831d0bb79be6969b9cdaf244d0ddb7` |
| P041 sparse test | `135f09300c2cb08f13a0a3cf8f38a7ce9bf18ca7dc0c12eb9c1c6069e2a4c45f` |
| P042 harness | `eb4360176646164a5e313acd2d722887dab0005dd2a1e8dd13f398fa6402354c` |
| P042 raw | `f9230876e9fe14d4a3aaef1f32c02e774f36ec18971887ae68f36d5a60084864` |
| P042 report | `f7e4f13f9dc28db498dcbdad92893a4463d76f38807df3a62db6eab797720f70` |
| P043 harness | `4496bd2311841293d972aa5612754c20f5950383e943a72b109e84686b59b9b8` |
| P043 raw | `8e4105b3d0ea610424751eeb5fda3ddfd825d45859c9ab43968aa0b890a3e2d8` |
| P043 reconciled report | `5688698e46ee89dec992d90aaae5502f125560ff9098d19b2e98bc7011660594` |
| P044 harness | `61ca1f6b3c6d72d0f4df024852591a5dfb3209691495e64552a53b08d9958dd7` |
| P044 raw | `8c7368afaca4e4475e3794c0e73d41a1aaf8c2a81005643b7463e428aa973d8b` |
| P044 report | `5139b016a49cbe791c95d1f7b72d3fdeefbc9016bdef9db0708e0777a4f88ccc` |
| P045 harness | `54fa273d8ce7a6b584c4e34f4cc8f484f858c848f6d92d974316614a5a5c4c5f` |
| P045 raw | `66ac235203f641c3ce8e8d28eba77ddcc732e86089006745699e819b9fd763d1` |
| P045 reconciled report | `ebf0ee6d4c854a98fd91837efa453759dc8f64795abc2eb2ee651baccf054902` |

## 9. Final Git status

At P047 preflight:

```text
## feat/dqi-decoder...origin/feat/dqi-decoder
 M docs/research/DQI_P034B_EEA_SOURCE_REFINEMENT_PROOF.md
 M src/dqi_decoder/__init__.py
 M src/dqi_decoder/syndrome.py
?? benchmarks/
?? docs/research/DQI_P041_SPARSE_SYNDROME_IMPLEMENTATION_REPORT.md
?? docs/research/DQI_P042_SPARSE_SYNDROME_BENCHMARK_REPORT.md
?? docs/research/DQI_P043_DENSITY_CROSSOVER_VALIDATION_REPORT.md
?? docs/research/DQI_P044_FINE_CROSSOVER_CONFIRMATION_REPORT.md
?? docs/research/DQI_P045_INDEPENDENT_SESSION_CROSSOVER_REPORT.md
?? src/dqi_decoder/__pycache__/
?? src/invsqrt_opt/
?? tests/__pycache__/
?? tests/dqi_decoder/__pycache__/
?? tests/dqi_decoder/test_p035_supplemental_eea_traces.py
?? tests/dqi_decoder/test_sparse_syndrome.py
```

No files were staged or committed. P047 only adds the blocker report under
`docs/research/`.
