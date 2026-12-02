#!/usr/bin/env python3
"""Correctness-gated dense-versus-sparse DQI syndrome benchmark."""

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
from pathlib import Path
from typing import Callable


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from dqi_decoder.field import FIELD_SIZE
from dqi_decoder.syndrome import (
    DQI_ERROR_SYMBOL_COUNT,
    compute_dqi_syndrome,
    compute_dqi_syndrome_sparse,
)


SUPPORT_WEIGHTS = (
    0,
    1,
    2,
    4,
    8,
    16,
    32,
    35,
    64,
    128,
    256,
    512,
    1024,
    2048,
    3072,
    4095,
)
WORKLOAD_SEED = 42042
ORDER_SEED = 42043
DEFAULT_WARMUPS = 3
DEFAULT_REPETITIONS = 30
METHODS = (
    "dense_baseline",
    "sparse_core",
    "sparse_end_to_end",
    "conversion_only",
)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_output(*args: str) -> str:
    return subprocess.check_output(
        ["git", *args],
        cwd=ROOT,
        text=True,
        stderr=subprocess.DEVNULL,
    ).strip()


def _generate_workload() -> list[dict[str, object]]:
    rng = random.Random(WORKLOAD_SEED)
    workloads = []
    for weight in SUPPORT_WEIGHTS:
        if weight == 0:
            positions: list[int] = []
        elif weight == 1:
            positions = [0]
        elif weight == DQI_ERROR_SYMBOL_COUNT:
            positions = list(range(DQI_ERROR_SYMBOL_COUNT))
        else:
            interior = rng.sample(
                range(1, DQI_ERROR_SYMBOL_COUNT - 1),
                weight - 2,
            )
            positions = [0, *interior, DQI_ERROR_SYMBOL_COUNT - 1]
            positions.sort()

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


def _canonical_workload_digest(workloads: list[dict[str, object]]) -> str:
    manifest = [
        {
            "support_weight": case["support_weight"],
            "entries": case["sparse_entries"],
        }
        for case in workloads
    ]
    encoded = json.dumps(
        manifest,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def _dense_to_sparse(dense: list[int]) -> list[tuple[int, int]]:
    return [
        (position, value)
        for position, value in enumerate(dense)
        if value != 0
    ]


def _quantile(values: list[int], fraction: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    proportion = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * proportion


def _summary(samples: list[int]) -> dict[str, float]:
    median = statistics.median(samples)
    return {
        "median_ns": median,
        "q1_ns": _quantile(samples, 0.25),
        "q3_ns": _quantile(samples, 0.75),
        "iqr_ns": _quantile(samples, 0.75) - _quantile(samples, 0.25),
        "mad_ns": statistics.median(
            [abs(sample - median) for sample in samples]
        ),
    }


def _power_multiplication_calls(exponent: int) -> int:
    if exponent == 0:
        return 0
    return exponent.bit_count() + exponent.bit_length() - 1


def _source_operation_counts(
    weight: int,
    entries: list[tuple[int, int]],
) -> dict[str, int]:
    dense_power_calls = sum(
        _power_multiplication_calls(exponent)
        for exponent in range(1, 71)
    )
    sparse_power_calls = sum(
        _power_multiplication_calls(position)
        for position, value in entries
        if value != 0
    )
    return {
        "nonzero_coordinates_processed": weight,
        "dense_field_multiplication_calls": (
            70 * DQI_ERROR_SYMBOL_COUNT + dense_power_calls
        ),
        "dense_field_addition_calls": 70 * DQI_ERROR_SYMBOL_COUNT,
        "dense_power_generation_multiplication_calls": dense_power_calls,
        "sparse_field_multiplication_calls": 70 * weight + sparse_power_calls,
        "sparse_field_addition_calls": 70 * weight,
        "sparse_power_generation_multiplication_calls": sparse_power_calls,
    }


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


def _prepare_methods(
    dense: list[int],
    sparse_entries: list[tuple[int, int]],
) -> dict[str, Callable[[], object]]:
    return {
        "dense_baseline": lambda: compute_dqi_syndrome(dense),
        "sparse_core": lambda: compute_dqi_syndrome_sparse(sparse_entries),
        "sparse_end_to_end": lambda: compute_dqi_syndrome_sparse(
            _dense_to_sparse(dense)
        ),
        "conversion_only": lambda: _dense_to_sparse(dense),
    }


def _validate_workloads(workloads: list[dict[str, object]]) -> None:
    for case in workloads:
        dense = case["dense"]
        sparse_entries = case["sparse_entries"]
        assert isinstance(dense, list)
        assert isinstance(sparse_entries, list)
        if len(dense) != DQI_ERROR_SYMBOL_COUNT:
            raise RuntimeError("workload dense vector has an invalid length")
        if len(sparse_entries) != case["support_weight"]:
            raise RuntimeError("workload sparse support has an invalid weight")
        if _dense_to_sparse(dense) != sparse_entries:
            raise RuntimeError("sparse workload does not match dense input")
        dense_result = compute_dqi_syndrome(dense)
        sparse_result = compute_dqi_syndrome_sparse(sparse_entries)
        if dense_result != sparse_result:
            raise RuntimeError(
                f"correctness preflight failed at weight "
                f"{case['support_weight']}"
            )


def _run_benchmark(
    workloads: list[dict[str, object]],
    warmups: int,
    repetitions: int,
) -> dict[str, object]:
    raw: dict[str, dict[str, list[int]]] = {}
    summary: dict[str, dict[str, object]] = {}
    order_rng = random.Random(ORDER_SEED)

    for case in workloads:
        weight = case["support_weight"]
        dense = case["dense"]
        sparse_entries = case["sparse_entries"]
        assert isinstance(dense, list)
        assert isinstance(sparse_entries, list)
        methods = _prepare_methods(dense, sparse_entries)
        case_raw = {method: [] for method in METHODS}

        for _ in range(warmups):
            method_order = list(METHODS)
            order_rng.shuffle(method_order)
            for method in method_order:
                methods[method]()

        for _ in range(repetitions):
            method_order = list(METHODS)
            order_rng.shuffle(method_order)
            for method in method_order:
                start = time.perf_counter_ns()
                methods[method]()
                case_raw[method].append(time.perf_counter_ns() - start)

        case_summary = {
            method: _summary(case_raw[method])
            for method in METHODS
        }
        dense_median = case_summary["dense_baseline"]["median_ns"]
        core_median = case_summary["sparse_core"]["median_ns"]
        end_to_end_median = case_summary["sparse_end_to_end"]["median_ns"]
        case_summary["sparse_core_speedup"] = dense_median / core_median
        case_summary["sparse_end_to_end_speedup"] = (
            dense_median / end_to_end_median
        )
        case_summary["support_density"] = weight / DQI_ERROR_SYMBOL_COUNT

        key = str(weight)
        raw[key] = case_raw
        summary[key] = {
            "support_weight": weight,
            "support_density": weight / DQI_ERROR_SYMBOL_COUNT,
            "timings": case_summary,
            "source_operation_counts": _source_operation_counts(
                weight,
                sparse_entries,
            ),
        }

    return {"raw_timing_samples_ns": raw, "summary_by_weight": summary}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warmups", type=int, default=DEFAULT_WARMUPS)
    parser.add_argument("--repetitions", type=int, default=DEFAULT_REPETITIONS)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT
        / "benchmarks/dqi_decoder/results/P042_RAW_RESULTS.json",
    )
    args = parser.parse_args()
    if args.warmups < 0 or args.repetitions < 1:
        parser.error("warmups must be nonnegative and repetitions must be positive")

    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        raise FileExistsError(f"refusing to overwrite existing results: {output}")

    workloads = _generate_workload()
    print("Correctness preflight: comparing all fixed workloads before timing.")
    _validate_workloads(workloads)
    print("Correctness preflight: PASS for all support weights.")

    measured = _run_benchmark(workloads, args.warmups, args.repetitions)
    field_path = ROOT / "src/dqi_decoder/field.py"
    syndrome_path = ROOT / "src/dqi_decoder/syndrome.py"
    test_path = ROOT / "tests/dqi_decoder/test_sparse_syndrome.py"
    results = {
        "metadata": {
            "experiment": "P042 dense versus sparse DQI syndrome",
            "git_root": str(ROOT),
            "git_branch": _git_output("branch", "--show-current"),
            "git_head": _git_output("rev-parse", "HEAD"),
            "python_version": sys.version,
            "python_implementation": platform.python_implementation(),
            "os": platform.platform(),
            "machine": platform.machine(),
            "cpu": _cpu_description(),
            "physical_memory_bytes": _physical_memory_bytes(),
            "source_sha256": {
                str(path.relative_to(ROOT)): _sha256_file(path)
                for path in (syndrome_path, field_path, test_path)
            },
            "workload_seed": WORKLOAD_SEED,
            "execution_order_seed": ORDER_SEED,
            "support_weights": SUPPORT_WEIGHTS,
            "workload_digest_sha256": _canonical_workload_digest(workloads),
            "warmups_per_method_per_weight": args.warmups,
            "measured_repetitions_per_method_per_weight": args.repetitions,
            "timing_clock": "time.perf_counter_ns",
            "execution_order": "deterministically shuffled/interleaved per repetition",
            "peak_memory": {
                "measured": False,
                "reason": (
                    "No memory profiler was used to avoid instrumentation "
                    "overhead and mixed allocator/process accounting."
                ),
            },
        },
        **measured,
    }

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as results_file:
        json.dump(results, results_file, indent=2, sort_keys=True)
        results_file.write("\n")
    print(f"Raw results written to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
