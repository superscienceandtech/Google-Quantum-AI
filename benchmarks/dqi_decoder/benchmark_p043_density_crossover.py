#!/usr/bin/env python3
"""Repeated, correctness-gated P043 sparse/dense density crossover benchmark."""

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


FINE_WEIGHTS = tuple(range(3072, 4065, 32)) + (4095,)
ANCHOR_WEIGHTS = (2048, 2560, 2816, 2944)
SUPPORT_WEIGHTS = tuple(sorted(set(FINE_WEIGHTS + ANCHOR_WEIGHTS)))
BATCH_COUNT = 5
WORKLOAD_SEED_BASE = 43042
ORDER_SEED_BASE = 43043
BOOTSTRAP_SEED = 43044
BOOTSTRAP_RESAMPLES = 20_000
CONFIDENCE_LEVEL = 0.95
WARMUPS = 3
REPETITIONS = 30
METHODS = (
    "dense_baseline",
    "sparse_core",
    "conversion_only",
    "sparse_end_to_end",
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


def _generate_workload(batch_index: int) -> list[dict[str, object]]:
    rng = random.Random(WORKLOAD_SEED_BASE + batch_index)
    workloads = []
    for weight in SUPPORT_WEIGHTS:
        if weight == DQI_ERROR_SYMBOL_COUNT:
            positions = list(range(DQI_ERROR_SYMBOL_COUNT))
        else:
            interior_count = weight - 2
            if interior_count < 0:
                positions = [0] if weight == 1 else []
            else:
                interior = rng.sample(
                    range(1, DQI_ERROR_SYMBOL_COUNT - 1),
                    interior_count,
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


def _workload_manifest(workloads: list[dict[str, object]]) -> list[dict[str, object]]:
    return [
        {
            "support_weight": case["support_weight"],
            "entries": case["sparse_entries"],
        }
        for case in workloads
    ]


def _manifest_digest(workloads: list[dict[str, object]]) -> str:
    encoded = json.dumps(
        _workload_manifest(workloads),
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
    part = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * part


def _summary(samples: list[int]) -> dict[str, float | int]:
    median = statistics.median(samples)
    q1 = _quantile(samples, 0.25)
    q3 = _quantile(samples, 0.75)
    return {
        "sample_count": len(samples),
        "median_ns": median,
        "q1_ns": q1,
        "q3_ns": q3,
        "iqr_ns": q3 - q1,
        "mad_ns": statistics.median([abs(value - median) for value in samples]),
        "min_ns": min(samples),
        "max_ns": max(samples),
    }


def _validate_workloads(workloads: list[dict[str, object]]) -> None:
    for case in workloads:
        dense = case["dense"]
        entries = case["sparse_entries"]
        weight = case["support_weight"]
        assert isinstance(dense, list)
        assert isinstance(entries, list)
        if len(dense) != DQI_ERROR_SYMBOL_COUNT:
            raise RuntimeError(f"invalid dense length at weight {weight}")
        if len(entries) != weight:
            raise RuntimeError(f"invalid sparse support at weight {weight}")
        if len({position for position, _ in entries}) != weight:
            raise RuntimeError(f"duplicate workload positions at weight {weight}")
        if _dense_to_sparse(dense) != entries:
            raise RuntimeError(f"dense/sparse inputs differ at weight {weight}")
        dense_result = compute_dqi_syndrome(dense)
        sparse_result = compute_dqi_syndrome_sparse(entries)
        if dense_result != sparse_result:
            raise RuntimeError(f"correctness mismatch at weight {weight}")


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


def _run_batch(
    workloads: list[dict[str, object]],
    batch_index: int,
) -> dict[str, object]:
    order_rng = random.Random(ORDER_SEED_BASE + batch_index)
    batch_raw: dict[str, dict[str, list[int]]] = {}
    batch_summary: dict[str, dict[str, object]] = {}

    for case in workloads:
        weight = case["support_weight"]
        dense = case["dense"]
        entries = case["sparse_entries"]
        assert isinstance(dense, list)
        assert isinstance(entries, list)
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
        density = weight / DQI_ERROR_SYMBOL_COUNT
        key = str(weight)
        batch_raw[key] = samples
        batch_summary[key] = {
            "support_weight": weight,
            "support_density": density,
            "methods": summaries,
        }

    return {
        "batch_index": batch_index,
        "workload_seed": WORKLOAD_SEED_BASE + batch_index,
        "execution_order_seed": ORDER_SEED_BASE + batch_index,
        "workload_digest_sha256": _manifest_digest(workloads),
        "raw_timing_samples_ns": batch_raw,
        "summary_by_weight": batch_summary,
    }


def _metadata() -> dict[str, object]:
    syndrome_path = ROOT / "src/dqi_decoder/syndrome.py"
    field_path = ROOT / "src/dqi_decoder/field.py"
    test_path = ROOT / "tests/dqi_decoder/test_sparse_syndrome.py"
    benchmark_path = Path(__file__).resolve()
    cpu = platform.processor() or None
    if not cpu:
        try:
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.lower().startswith("model name"):
                    cpu = line.partition(":")[2].strip()
                    break
        except OSError:
            pass
    try:
        memory_bytes = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (AttributeError, OSError, ValueError):
        memory_bytes = None
    return {
        "experiment": "P043 fine-grained DQI sparse/dense crossover",
        "git_root": str(ROOT),
        "git_branch": _git_output("branch", "--show-current"),
        "git_head": _git_output("rev-parse", "HEAD"),
        "python_version": sys.version,
        "python_implementation": platform.python_implementation(),
        "os": platform.platform(),
        "machine": platform.machine(),
        "cpu": cpu,
        "physical_memory_bytes": memory_bytes,
        "source_sha256": {
            str(path.relative_to(ROOT)): _sha256_file(path)
            for path in (syndrome_path, field_path, test_path, benchmark_path)
        },
        "fine_support_weights": list(FINE_WEIGHTS),
        "anchor_support_weights": list(ANCHOR_WEIGHTS),
        "support_weights": list(SUPPORT_WEIGHTS),
        "batch_count": BATCH_COUNT,
        "warmups_per_method_per_weight_per_batch": WARMUPS,
        "repetitions_per_method_per_weight_per_batch": REPETITIONS,
        "workload_seed_base": WORKLOAD_SEED_BASE,
        "execution_order_seed_base": ORDER_SEED_BASE,
        "timing_clock": "time.perf_counter_ns",
        "execution_order": "deterministically shuffled/interleaved per repetition",
        "memory_measurement": {
            "performed": False,
            "reason": "No memory profiler was used; memory is not inferred from object sizes.",
        },
        "bootstrap": {
            "method": "hierarchical paired bootstrap",
            "pairing": (
                "dense and candidate timings at matching repetition indices "
                "within each batch and support weight"
            ),
            "resamples": BOOTSTRAP_RESAMPLES,
            "confidence_level": CONFIDENCE_LEVEL,
            "seed": BOOTSTRAP_SEED,
            "interval": "percentile",
            "resampling": (
                "sample five batches with replacement; within each selected "
                "batch sample 30 paired repetition indices with replacement"
            ),
        },
    }


def _persist(path: Path, results: dict[str, object]) -> None:
    with path.open("w", encoding="utf-8") as output:
        json.dump(results, output, indent=2, sort_keys=True)
        output.write("\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-index", type=int, required=True, choices=range(1, 6))
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "benchmarks/dqi_decoder/results/P043_RAW_RESULTS.json",
    )
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        existing = json.loads(output.read_text(encoding="utf-8"))
        expected_metadata = _metadata()
        existing_metadata = existing["metadata"]
        benchmark_key = "benchmarks/dqi_decoder/benchmark_p043_density_crossover.py"
        previous_harness_digest = existing_metadata["source_sha256"][
            benchmark_key
        ]
        comparable_existing = json.loads(json.dumps(existing_metadata))
        comparable_expected = json.loads(json.dumps(expected_metadata))
        comparable_existing["source_sha256"].pop(benchmark_key, None)
        comparable_expected["source_sha256"].pop(benchmark_key, None)
        if comparable_existing != comparable_expected:
            raise RuntimeError("existing results metadata does not match this run")
        if any(
            batch["batch_index"] == args.batch_index
            for batch in existing["batches"]
        ):
            raise FileExistsError(
                f"batch {args.batch_index} already exists in {output}"
            )
        results = existing
        for batch in results["batches"]:
            batch.setdefault("benchmark_script_sha256", previous_harness_digest)
    else:
        if args.batch_index != 1:
            raise FileNotFoundError(
                "batch 1 must initialize the P043 result file first"
            )
        results = {"metadata": _metadata(), "batches": []}

    workloads = _generate_workload(args.batch_index)
    print(
        f"Batch {args.batch_index}: correctness preflight for "
        f"{len(workloads)} support weights."
    )
    _validate_workloads(workloads)
    print(f"Batch {args.batch_index}: correctness preflight PASS.")

    batch = _run_batch(workloads, args.batch_index)
    batch["benchmark_script_sha256"] = _sha256_file(Path(__file__).resolve())
    results["batches"].append(batch)
    results["batches"].sort(key=lambda row: row["batch_index"])
    output.parent.mkdir(parents=True, exist_ok=True)
    _persist(output, results)
    print(
        f"Batch {args.batch_index} complete; raw samples persisted to {output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
