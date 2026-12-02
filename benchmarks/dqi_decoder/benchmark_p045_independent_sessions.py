#!/usr/bin/env python3
"""P045 independent-session dense/sparse DQI syndrome crossover benchmark."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
TESTS = ROOT / "tests/dqi_decoder"
for import_path in (str(SRC), str(TESTS)):
    if import_path not in sys.path:
        sys.path.insert(0, import_path)

from dqi_decoder.field import FIELD_SIZE
from dqi_decoder.syndrome import (
    DQI_ERROR_SYMBOL_COUNT,
    compute_dqi_syndrome,
    compute_dqi_syndrome_sparse,
)
from test_p033_production_field_validation import _ref_syndrome


FINE_WEIGHTS = tuple(range(3088, 3233, 8))
ANCHOR_WEIGHTS = (3008, 3040, 3072, 3080, 3240, 3248, 3264, 3328, 4095)
SUPPORT_WEIGHTS = tuple(sorted(set(FINE_WEIGHTS + ANCHOR_WEIGHTS)))
SESSION_COUNT = 5
WORKLOAD_SEED_BASE = 46040
ORDER_SEED_BASE = 56040
BOOTSTRAP_SEED = 46041
BOOTSTRAP_RESAMPLES = 20_000
CONFIDENCE_LEVEL = 0.95
PRACTICAL_EFFECT = 0.02
WARMUPS = 3
REPETITIONS = 30
METHODS = (
    "dense_baseline",
    "sparse_core",
    "conversion_only",
    "sparse_end_to_end",
)
OUTPUT_PATH = ROOT / "benchmarks/dqi_decoder/results/P045_RAW_RESULTS.json"
SCRIPT_PATH = Path(__file__).resolve()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _git_output(*args: str) -> str:
    return subprocess.check_output(
        ["git", *args],
        cwd=ROOT,
        text=True,
        stderr=subprocess.DEVNULL,
    ).strip()


def _cpu_description() -> str | None:
    if platform.processor():
        return platform.processor()
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.lower().startswith("model name"):
                return line.partition(":")[2].strip()
    except OSError:
        return None
    return None


def _physical_memory_bytes() -> int | None:
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (AttributeError, OSError, ValueError):
        return None


def _generate_workloads(session_index: int) -> list[dict[str, object]]:
    rng = random.Random(WORKLOAD_SEED_BASE + session_index)
    workloads = []
    for weight in SUPPORT_WEIGHTS:
        positions = sorted(rng.sample(range(DQI_ERROR_SYMBOL_COUNT), weight))
        entries = [
            (position, rng.randrange(1, FIELD_SIZE))
            for position in positions
        ]
        dense = [0] * DQI_ERROR_SYMBOL_COUNT
        for position, value in entries:
            dense[position] = value
        workloads.append(
            {
                "support_weight": weight,
                "dense": dense,
                "sparse_entries": entries,
            }
        )
    return workloads


def _manifest(workloads: list[dict[str, object]]) -> list[dict[str, object]]:
    return [
        {
            "support_weight": case["support_weight"],
            "entries": case["sparse_entries"],
        }
        for case in workloads
    ]


def _workload_digest(workloads: list[dict[str, object]]) -> str:
    encoded = json.dumps(
        _manifest(workloads),
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return _sha256_bytes(encoded)


def _single_workload_digest(case: dict[str, object]) -> str:
    encoded = json.dumps(
        {
            "support_weight": case["support_weight"],
            "entries": case["sparse_entries"],
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return _sha256_bytes(encoded)


def _dense_to_sparse(dense: list[int]) -> list[tuple[int, int]]:
    return [
        (position, value)
        for position, value in enumerate(dense)
        if value != 0
    ]


def _quantile(values: list[float | int], fraction: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    part = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * part


def _summary(samples: list[int]) -> dict[str, float | int]:
    median = statistics.median(samples)
    return {
        "sample_count": len(samples),
        "median_ns": median,
        "mean_ns": statistics.mean(samples),
        "min_ns": min(samples),
        "max_ns": max(samples),
        "q1_ns": _quantile(samples, 0.25),
        "q3_ns": _quantile(samples, 0.75),
        "iqr_ns": _quantile(samples, 0.75) - _quantile(samples, 0.25),
        "mad_ns": statistics.median(
            [abs(sample - median) for sample in samples]
        ),
    }


def _validate_workloads(
    session_index: int,
    workloads: list[dict[str, object]],
) -> dict[str, object]:
    cases = []
    for case in workloads:
        dense = case["dense"]
        entries = case["sparse_entries"]
        weight = case["support_weight"]
        if len(dense) != DQI_ERROR_SYMBOL_COUNT:
            raise RuntimeError(f"invalid dense length at support {weight}")
        if len(entries) != weight:
            raise RuntimeError(f"invalid sparse support at support {weight}")
        positions = [position for position, _ in entries]
        if len(set(positions)) != weight:
            raise RuntimeError(f"duplicate positions at support {weight}")
        if any(not 0 <= value < FIELD_SIZE for value in dense):
            raise RuntimeError(f"invalid field value at support {weight}")
        if any(value == 0 for _, value in entries):
            raise RuntimeError(f"zero sparse value at support {weight}")
        if _dense_to_sparse(dense) != entries:
            raise RuntimeError(f"dense/sparse mismatch at support {weight}")

        dense_output = compute_dqi_syndrome(dense)
        sparse_output = compute_dqi_syndrome_sparse(entries)
        reference_output = _ref_syndrome(tuple(entries))
        if dense_output != sparse_output:
            raise RuntimeError(f"dense/sparse mismatch at support {weight}")
        if dense_output != reference_output:
            raise RuntimeError(f"oracle mismatch at support {weight}")
        cases.append(
            {
                "support_weight": weight,
                "support_density": weight / DQI_ERROR_SYMBOL_COUNT,
                "workload_digest_sha256": _single_workload_digest(case),
                "dense_length": len(dense),
                "sparse_entry_count": len(entries),
                "positions_unique": True,
                "dense_sparse_representation_equal": True,
                "dense_sparse_syndrome_equal": True,
                "independent_reference_equal": True,
                "syndrome_count": len(dense_output),
            }
        )
    return {
        "session_index": session_index,
        "workload_seed": WORKLOAD_SEED_BASE + session_index,
        "execution_order_seed": ORDER_SEED_BASE + session_index,
        "workload_digest_sha256": _workload_digest(workloads),
        "cases": cases,
        "status": "passed",
    }


def _metadata() -> dict[str, object]:
    source_paths = (
        "src/dqi_decoder/syndrome.py",
        "src/dqi_decoder/field.py",
        "tests/dqi_decoder/test_sparse_syndrome.py",
        "tests/dqi_decoder/test_p033_production_field_validation.py",
        "benchmarks/dqi_decoder/benchmark_p045_independent_sessions.py",
    )
    return {
        "experiment": "P045 independent-session sparse/dense crossover",
        "preregistered_at_utc": _utc_now(),
        "git_root": _git_output("rev-parse", "--show-toplevel"),
        "git_branch": _git_output("branch", "--show-current"),
        "git_head": _git_output("rev-parse", "HEAD"),
        "python_implementation": platform.python_implementation(),
        "python_version": sys.version,
        "os": platform.platform(),
        "machine": platform.machine(),
        "cpu": _cpu_description(),
        "physical_memory_bytes": _physical_memory_bytes(),
        "fine_support_weights": list(FINE_WEIGHTS),
        "anchor_support_weights": list(ANCHOR_WEIGHTS),
        "support_weights": list(SUPPORT_WEIGHTS),
        "session_count": SESSION_COUNT,
        "warmups_per_method_per_weight_per_session": WARMUPS,
        "repetitions_per_method_per_weight_per_session": REPETITIONS,
        "workload_seed_base": WORKLOAD_SEED_BASE,
        "execution_order_seed_base": ORDER_SEED_BASE,
        "timing_clock": "time.perf_counter_ns",
        "execution_order": "deterministically shuffled/interleaved per repetition",
        "expected_raw_timing_samples": (
            len(SUPPORT_WEIGHTS) * 4 * REPETITIONS * SESSION_COUNT
        ),
        "methods": {
            "dense_baseline": "compute_dqi_syndrome(dense)",
            "sparse_core": "compute_dqi_syndrome_sparse(prebuilt_sparse_entries)",
            "conversion_only": "dense-to-sparse conversion",
            "sparse_end_to_end": "dense-to-sparse conversion plus sparse computation",
        },
        "practical_effect": {
            "threshold": PRACTICAL_EFFECT,
            "speedup_sparse_practical": 1 + PRACTICAL_EFFECT,
            "speedup_dense_practical": 1 / (1 + PRACTICAL_EFFECT),
        },
        "bootstrap": {
            "method": "hierarchical paired cluster bootstrap",
            "resamples": BOOTSTRAP_RESAMPLES,
            "confidence_level": CONFIDENCE_LEVEL,
            "seed": BOOTSTRAP_SEED,
            "interval": "percentile",
            "pairing": "dense and sparse end-to-end observations at matching repetition indices",
            "resampling": (
                "sample five session indices with replacement; within each "
                "selected session sample 30 paired repetition indices with "
                "replacement; compute dense median / sparse end-to-end median"
            ),
        },
        "source_sha256": {
            path: _sha256_file(ROOT / path)
            for path in source_paths
        },
        "failed_or_incomplete_sessions": [],
    }


def _persist(path: Path, data: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temp.replace(path)


def _initialize(path: Path) -> dict[str, object]:
    if path.exists():
        raise FileExistsError(f"refusing to overwrite P045 results: {path}")
    data: dict[str, object] = {
        "metadata": _metadata(),
        "preflight": {
            "status": "running",
            "started_at_utc": _utc_now(),
            "test_commands": [
                "PYTHONPATH=src:tests/dqi_decoder python -m unittest test_sparse_syndrome",
                "PYTHONPATH=src:tests/dqi_decoder python -m unittest test_syndrome",
                "PYTHONPATH=src:tests/dqi_decoder python -m unittest test_p033_production_field_validation",
            ],
            "test_results": "run by P045 preflight; see report",
            "oracle": "test_p033_production_field_validation._ref_syndrome",
            "sessions": [],
        },
        "session_statuses": {
            str(index): {
                "status": "awaiting_preflight",
                "workload_seed": WORKLOAD_SEED_BASE + index,
                "execution_order_seed": ORDER_SEED_BASE + index,
            }
            for index in range(1, SESSION_COUNT + 1)
        },
        "sessions": [],
        "analysis": None,
    }
    _persist(path, data)
    try:
        for session_index in range(1, SESSION_COUNT + 1):
            workloads = _generate_workloads(session_index)
            evidence = _validate_workloads(session_index, workloads)
            data["preflight"]["sessions"].append(evidence)
            data["session_statuses"][str(session_index)]["status"] = (
                "preflight_passed"
            )
            _persist(path, data)
            print(
                f"Preflight session {session_index}/5 PASS: "
                f"{len(SUPPORT_WEIGHTS)} weights",
                flush=True,
            )
        data["preflight"]["status"] = "passed"
        data["preflight"]["completed_at_utc"] = _utc_now()
        _persist(path, data)
    except BaseException as error:
        data["preflight"]["status"] = "failed"
        data["preflight"]["failure"] = {
            "type": type(error).__name__,
            "message": str(error),
            "recorded_at_utc": _utc_now(),
        }
        _persist(path, data)
        raise
    return data


def _methods(
    dense: list[int],
    entries: list[tuple[int, int]],
) -> dict[str, Callable[[], object]]:
    return {
        "dense_baseline": lambda: compute_dqi_syndrome(dense),
        "sparse_core": lambda: compute_dqi_syndrome_sparse(entries),
        "conversion_only": lambda: _dense_to_sparse(dense),
        "sparse_end_to_end": lambda: compute_dqi_syndrome_sparse(
            _dense_to_sparse(dense)
        ),
    }


def _run_session(
    session_index: int,
    workloads: list[dict[str, object]],
) -> dict[str, object]:
    order_rng = random.Random(ORDER_SEED_BASE + session_index)
    pid = os.getpid()
    started = _utc_now()
    raw_by_weight: dict[str, dict[str, list[int]]] = {}
    summary_by_weight: dict[str, dict[str, object]] = {}
    for case in workloads:
        weight = case["support_weight"]
        dense = case["dense"]
        entries = case["sparse_entries"]
        call = _methods(dense, entries)
        samples = {method: [] for method in METHODS}
        for _ in range(WARMUPS):
            order = list(METHODS)
            order_rng.shuffle(order)
            for method in order:
                call[method]()
        for _ in range(REPETITIONS):
            order = list(METHODS)
            order_rng.shuffle(order)
            for method in order:
                start = time.perf_counter_ns()
                call[method]()
                samples[method].append(time.perf_counter_ns() - start)
        summaries = {
            method: _summary(samples[method])
            for method in METHODS
        }
        dense_median = summaries["dense_baseline"]["median_ns"]
        summaries["sparse_core_speedup"] = (
            dense_median / summaries["sparse_core"]["median_ns"]
        )
        summaries["sparse_end_to_end_speedup"] = (
            dense_median / summaries["sparse_end_to_end"]["median_ns"]
        )
        key = str(weight)
        raw_by_weight[key] = samples
        summary_by_weight[key] = {
            "support_weight": weight,
            "support_density": weight / DQI_ERROR_SYMBOL_COUNT,
            "methods": summaries,
        }
        print(
            f"Session {session_index} weight {weight}: "
            f"e2e speedup="
            f"{summaries['sparse_end_to_end_speedup']:.3f}",
            flush=True,
        )
    return {
        "session_index": session_index,
        "session_id": f"P045-session-{session_index}-pid-{pid}",
        "process_pid": pid,
        "process_started_at_utc": started,
        "process_completed_at_utc": _utc_now(),
        "workload_seed": WORKLOAD_SEED_BASE + session_index,
        "execution_order_seed": ORDER_SEED_BASE + session_index,
        "workload_digest_sha256": _workload_digest(workloads),
        "benchmark_script_sha256": _sha256_file(SCRIPT_PATH),
        "environment": {
            "python_version": sys.version,
            "platform": platform.platform(),
            "machine": platform.machine(),
            "cpu": _cpu_description(),
            "physical_memory_bytes": _physical_memory_bytes(),
        },
        "raw_timing_samples_ns": raw_by_weight,
        "summary_by_weight": summary_by_weight,
    }


def _load(path: Path) -> dict[str, object]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["metadata"]["support_weights"] != list(SUPPORT_WEIGHTS):
        raise RuntimeError("P045 support-weight metadata mismatch")
    if data["preflight"]["status"] != "passed":
        raise RuntimeError("P045 correctness preflight has not passed")
    return data


def _classify(
    median_speedup: float,
    interval: tuple[float, float],
    session_speedups: list[float],
) -> str:
    low, high = interval
    sparse_threshold = 1 + PRACTICAL_EFFECT
    dense_threshold = 1 / (1 + PRACTICAL_EFFECT)
    all_sparse = all(value > 1 for value in session_speedups)
    all_dense = all(value < 1 for value in session_speedups)
    if low > sparse_threshold and all_sparse:
        return "SPARSE CLEARLY FASTER"
    if low > 1 and median_speedup <= sparse_threshold and all_sparse:
        return "SPARSE MARGINALLY FASTER"
    if high < dense_threshold and all_dense:
        return "DENSE CLEARLY FASTER"
    if high < 1 and median_speedup >= dense_threshold and all_dense:
        return "DENSE MARGINALLY FASTER"
    if low <= 1 <= high and dense_threshold <= median_speedup <= sparse_threshold:
        return "NO RELIABLE DIFFERENCE"
    return "INCONCLUSIVE"


def _bootstrap_interval(
    sessions: list[dict[str, object]],
    weight: int,
    rng: random.Random,
) -> tuple[float, float]:
    estimates = []
    for _ in range(BOOTSTRAP_RESAMPLES):
        selected = rng.choices(sessions, k=SESSION_COUNT)
        dense = []
        sparse = []
        for session in selected:
            raw = session["raw_timing_samples_ns"][str(weight)]
            indices = rng.choices(range(REPETITIONS), k=REPETITIONS)
            dense.extend(raw["dense_baseline"][i] for i in indices)
            sparse.extend(raw["sparse_end_to_end"][i] for i in indices)
        estimates.append(
            statistics.median(dense) / statistics.median(sparse)
        )
    return (
        _quantile(estimates, 0.025),
        _quantile(estimates, 0.975),
    )


def _analyze(data: dict[str, object]) -> dict[str, object]:
    sessions = sorted(
        data["sessions"],
        key=lambda session: session["session_index"],
    )
    if len(sessions) != SESSION_COUNT:
        raise RuntimeError("five completed sessions are required")
    rng = random.Random(BOOTSTRAP_SEED)
    per_weight = {}
    for weight in SUPPORT_WEIGHTS:
        pooled = {
            method: _summary(
                [
                    sample
                    for session in sessions
                    for sample in session["raw_timing_samples_ns"][str(weight)][method]
                ]
            )
            for method in METHODS
        }
        dense_median = pooled["dense_baseline"]["median_ns"]
        core_speedup = dense_median / pooled["sparse_core"]["median_ns"]
        end_speedup = dense_median / pooled["sparse_end_to_end"]["median_ns"]
        session_speedups = [
            session["summary_by_weight"][str(weight)]["methods"][
                "sparse_end_to_end_speedup"
            ]
            for session in sessions
        ]
        interval = _bootstrap_interval(sessions, weight, rng)
        classification = _classify(
            end_speedup,
            interval,
            session_speedups,
        )
        per_weight[str(weight)] = {
            "support_weight": weight,
            "support_density": weight / DQI_ERROR_SYMBOL_COUNT,
            "method_summaries_pooled_raw_samples": pooled,
            "core_speedup": core_speedup,
            "end_to_end_speedup": end_speedup,
            "per_session_end_to_end_speedups": session_speedups,
            "end_to_end_speedup_ci_95": list(interval),
            "classification": classification,
            "conversion_median_ns": pooled["conversion_only"]["median_ns"],
            "conversion_share_of_sparse_end_to_end_median": (
                pooled["conversion_only"]["median_ns"]
                / pooled["sparse_end_to_end"]["median_ns"]
            ),
        }
    return {
        "generated_at_utc": _utc_now(),
        "aggregation": (
            "pooled per-method statistics use 150 raw observations "
            "(30 repetitions x 5 sessions); session speedups remain separate"
        ),
        "per_weight": per_weight,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--preflight-only", action="store_true")
    operation.add_argument("--session-index", type=int, choices=range(1, 6))
    operation.add_argument("--analyze", action="store_true")
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if args.preflight_only:
        _initialize(output)
        print(f"P045 all-session workload preflight passed at {output}")
        return 0

    data = _load(output)
    if args.session_index is not None:
        index = args.session_index
        status = data["session_statuses"][str(index)]
        if status["status"] == "complete":
            raise FileExistsError(f"session {index} is already complete")
        if status["status"] != "preflight_passed":
            raise RuntimeError(
                f"session {index} is unavailable: {status['status']}"
            )
        workloads = _generate_workloads(index)
        evidence = next(
            item
            for item in data["preflight"]["sessions"]
            if item["session_index"] == index
        )
        if _workload_digest(workloads) != evidence["workload_digest_sha256"]:
            raise RuntimeError(f"session {index} workload changed")
        status.update({"status": "running", "started_at_utc": _utc_now()})
        _persist(output, data)
        try:
            session = _run_session(index, workloads)
            data["sessions"].append(session)
            data["sessions"].sort(
                key=lambda row: row["session_index"]
            )
            status.update(
                {
                    "status": "complete",
                    "completed_at_utc": session["process_completed_at_utc"],
                }
            )
            _persist(output, data)
        except BaseException as error:
            status.update(
                {
                    "status": "failed_or_interrupted",
                    "failure": {
                        "type": type(error).__name__,
                        "message": str(error),
                        "recorded_at_utc": _utc_now(),
                    },
                }
            )
            data["metadata"]["failed_or_incomplete_sessions"].append(index)
            _persist(output, data)
            raise
        print(f"Session {index} complete and persisted to {output}")
        return 0

    data["analysis"] = _analyze(data)
    _persist(output, data)
    print(f"P045 analysis persisted to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
