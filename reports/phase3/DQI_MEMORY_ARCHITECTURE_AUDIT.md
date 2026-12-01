# DQI Memory Architecture Audit

**Scope:** read-only investigation of the DQI OOM incident and the current
Windows/WSL/Linux memory configuration. No system settings were changed.

## Executive assessment

The verifier was killed by the Linux global OOM killer inside the WSL2
environment. Current measurements show a 16.99 GB Windows host, about
2.7 GiB of Windows available memory at measurement time, a Linux-visible
memory total of about 7.67 GiB, and a 2 GiB Linux swap device. The home
directory `.wslconfig` is absent. Linux-visible memory is broadly consistent
with Microsoft's documented default WSL2 memory allocation of 50% of
Windows memory. The observed 2 GiB swap does **not** match a direct
calculation of the documented 25%-of-Windows-memory default (about 4 GiB
for this host). Neither observation proves the incident-time VM cap or
configuration.

The kernel also recorded swap-device read/write errors during the incident.
This makes swap reliability a recovery blocker; increasing swap before
understanding those errors is not recommended.

## Architecture and configuration facts

Microsoft documents WSL2 as a managed lightweight utility VM running a
Linux kernel. The global `%UserProfile%\.wslconfig` controls WSL2 VM settings,
including memory and swap, while `/etc/wsl.conf` controls per-distribution
settings. Microsoft also notes that `.wslconfig` does not exist by default
and settings may require the WSL VM to stop and restart; `wsl --shutdown`
stops all running distributions. See
[Microsoft: Advanced settings configuration in WSL](https://learn.microsoft.com/en-us/windows/wsl/wsl-config)
and
[Microsoft: Comparing WSL versions](https://learn.microsoft.com/en-us/windows/wsl/compare-versions).

The Microsoft configuration reference currently documents these defaults:

- WSL2 VM memory: 50% of total Windows memory.
- WSL2 swap: 25% of Windows memory, rounded up to the nearest GB.
- Default swap-file path: `%Temp%\swap.vhdx`.
- `.wslconfig` is a global WSL setting, unlike the per-distro `/etc/wsl.conf`.

These are documented defaults, not measurements of this incident's effective
settings. The absent `.wslconfig` means no user-level override was found at
the documented path. It does not rule out other limits imposed by the host,
container orchestration, or the execution environment.

The Linux cgroup v2 documentation describes cgroups as hierarchical
resource-distribution controls and documents the memory controller's limit
and event interfaces:
[Linux kernel: Control Group v2](https://docs.kernel.org/admin-guide/cgroup-v2.html).
In this environment, `memory.max` and `memory.high` read `max`, while the
kernel incident record says `global_oom` and `CONSTRAINT_NONE`. The observed
failure therefore was not reported as a finite limit breach in the inspected
cgroup.

## Measured observations

### Windows host (current snapshot, not incident time)

Measured through read-only PowerShell CIM queries at
`2026-12-02T02:49:19.8011068+06:00`:

| Metric | Observation |
|---|---:|
| `Win32_ComputerSystem.TotalPhysicalMemory` | 16,985,608,192 bytes (about 15.82 GiB) |
| `Win32_PerfFormattedData_PerfOS_Memory.AvailableMBytes` | 2,705 MiB (about 2.64 GiB) |
| `Win32_OperatingSystem.FreePhysicalMemory` | 2,756,820 KB |
| User profile `.wslconfig` | Not present |
| `wsl.exe --status` | Default distribution Ubuntu; default version 2 |

These readings are a single current snapshot taken after the incident. They
cannot establish how much Windows memory was available at 02:27 on the
incident date.

### Linux/WSL (current snapshot, not incident time)

Measured at `2026-12-02T02:45:54+06:00`:

| Metric | Observation |
|---|---:|
| Kernel | Linux `6.18.58.1-microsoft-standard-WSL2`, x86_64 |
| `/proc/meminfo` `MemTotal` | 8,038,044 KB (about 7.67 GiB) |
| `/proc/meminfo` `MemAvailable` | 5,470,736 KB (about 5.22 GiB) |
| `/proc/meminfo` `SwapTotal` | 2,097,152 KB (2 GiB) |
| `/proc/meminfo` `SwapFree` | 1,654,440 KB (about 1.58 GiB) |
| `/proc/swaps` | `/dev/sdc`, 2 GiB; 442,712 KB in use |
| cgroup `memory.max` / `memory.high` | `max` / `max` |
| cgroup `memory.events` | `oom_kill 1`; other displayed OOM counters 0 |
| `/etc/wsl.conf` | `[boot] systemd=true`; default user only |

The separate Linux and Windows measurements were taken minutes apart and
must not be treated as simultaneous. `memory.current` and current swap use
are dynamic and are not used to reconstruct incident-time values.

### Incident-time kernel evidence

The retained kernel/journal records at 02:27:57 show:

- `oom-kill: constraint=CONSTRAINT_NONE ... global_oom ... task=python,pid=4795`
- `Out of memory: Killed process 4795 (python) ... anon-rss:5199192kB`
- `oom_reaper` subsequently reaped that process.
- Swap-device write errors on `/dev/sdc` followed at approximately 02:28:00;
  read errors were also logged.

The retained GNU time record reports a maximum RSS of 6,620,916 KB (about
6.31 GiB). This peak and the kernel's 5,199,192 KB anonymous RSS at the kill
are distinct measurements. The original evidence has no time series to
reconcile them. See
[`DQI_BASELINE_FAILURE_FORENSICS.md`](./DQI_BASELINE_FAILURE_FORENSICS.md)
for raw evidence hashes and the exact records.

## Interpretation and confidence

### Established

1. The Linux kernel global OOM killer terminated the verifier Python process.
2. The event was not logged as a cgroup memory-limit OOM.
3. Linux exposed 2 GiB of swap and the kernel logged swap I/O errors during
   the memory-pressure event.
4. No `.wslconfig` file was present at the Windows user's documented profile
   path at inspection time.
5. The current Windows host has limited available memory, but this is not an
   incident-time measurement.

### Consistent with evidence, but not proven

With about 15.82 GiB of current Windows physical memory, Microsoft's
documented 50% WSL memory default would be about 7.91 GiB. The observed Linux
`MemTotal` of about 7.67 GiB is broadly consistent with that. Using the
current Windows total, the documented default swap calculation would yield
about 4 GiB, while Linux reports 2 GiB. This is an unresolved configuration
discrepancy. It may reflect a different effective environment, an external
limitation, measurement timing, or another configuration path; the evidence
does not distinguish these explanations. The absence of `.wslconfig` is not
enough to assume the documented default was applied to the observed Linux
environment.

The current 2.64 GiB Windows available-memory reading also makes host memory
pressure plausible. It does not prove that Windows pressure caused the
incident's Linux global OOM. The OOM occurred within the WSL Linux kernel;
the amount of concurrent Windows/WSL demand at that time is unavailable.

### Unresolved

- Windows available memory at the moment of the OOM.
- Effective WSL2 VM memory limit at incident time and whether external
  container/runtime limits existed outside the visible cgroup.
- Why `/dev/sdc` returned swap I/O errors, whether those errors preceded the
  OOM, and whether swap was exhausted or otherwise unavailable.
- Whether the currently observed swap configuration matches the incident
  configuration.
- How much native Kickmix state/workspace was resident at peak.

Linux's memory-management documentation describes reclaim, anonymous-memory
swap behavior, and pressure-driven reclaim, but it does not identify the
specific source of this incident's device errors:
[Linux kernel: Memory management concepts](https://docs.kernel.org/admin-guide/mm/concepts.html).

## Recovery implications

1. Inspect the exact WSL memory and swap settings and the Windows host
   available-memory envelope before a future run.
2. Diagnose `/dev/sdc` and its backing storage before relying on or enlarging
   swap.
3. Prefer an isolated run on a host with available capacity above the
   measured 6.31 GiB process peak plus OS/runtime headroom. The current data
   does not establish a numeric safe margin.
4. Do not edit `.wslconfig`, restart WSL, resize swap, or alter Windows
   settings without separate approval. `wsl --shutdown` has system-wide
   impact on active WSL distributions.
5. Keep benchmark parameters and official artifact hashes fixed for any
   future authorized reproduction.

No WSL/Windows settings, official artifacts, or benchmark parameters were
changed during this audit.
