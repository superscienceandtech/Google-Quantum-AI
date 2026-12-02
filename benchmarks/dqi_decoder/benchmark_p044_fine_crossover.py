#!/usr/bin/env python3
"""Correctness-gated, repeated fine-grid dense/sparse syndrome benchmark."""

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


PRIMARY_WEIGHTS = tuple(range(3072, 3265, 16))
ANCHOR_WEIGHTS = (
    2816,
    2944,
    3008,
    3040,
    3072,
    3104,
    3168,
    3200,
    3232,
    3264,
    3328,
    3456,
    3584,
    3840,
    4095,
)
SUPPORT_WEIGHTS = tuple(sorted(set(PRIMARY_WEIGHTS + ANCHOR_WEIGHTS)))
BATCH_COUNT = 5
WORKLOAD_SEED_BASE = 44044
ORDER_SEED_BASE = 55044
BOOTSTRAP_SEED = 44045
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
OUTPUT_PATH = ROOT / "benchmarks/dqi_decoder/results/P044_RAW_RESULTS.json"
SCRIPT_PATH = Path(__file__).resolve()


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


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


def _generate_workloads(batch_index: int) -> list[dict[str, object]]:
    rng = random.Random(WORKLOAD_SEED_BASE + batch_index)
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
    batch_index: int,
    workloads: list[dict[str, object]],
) -> dict[str, object]:
    cases = []
    for case in workloads:
        dense = case["dense"]
        entries = case["sparse_entries"]
        weight = case["support_weight"]
        if not isinstance(dense, list) or not isinstance(entries, list):
            raise RuntimeError(f"invalid workload types at support {weight}")
        if len(dense) != DQI_ERROR_SYMBOL_COUNT:
            raise RuntimeError(f"invalid dense length at support {weight}")
        if len(entries) != weight:
            raise RuntimeError(f"invalid support count at support {weight}")
        positions = [position for position, _ in entries]
        if len(set(positions)) != weight:
            raise RuntimeError(f"duplicate positions at support {weight}")
        if any(not 0 <= value < FIELD_SIZE for value in dense):
            raise RuntimeError(f"invalid field value at support {weight}")
        if any(value == 0 for _, value in entries):
            raise RuntimeError(f"sparse entry is zero at support {weight}")
        if _dense_to_sparse(dense) != entries:
            raise RuntimeError(f"dense/sparse input mismatch at support {weight}")

        dense_output = compute_dqi_syndrome(dense)
        sparse_output = compute_dqi_syndrome_sparse(entries)
        reference_output = _ref_syndrome(tuple(entries))
        if dense_output != sparse_output:
            raise RuntimeError(f"dense/sparse syndrome mismatch at support {weight}")
        if dense_output != reference_output:
            raise RuntimeError(f"independent oracle mismatch at support {weight}")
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
        "batch_index": batch_index,
        "workload_seed": WORKLOAD_SEED_BASE + batch_index,
        "workload_digest_sha256": _workload_digest(workloads),
        "cases": cases,
    }


def _metadata() -> dict[str, object]:
    source_paths = (
        "src/dqi_decoder/syndrome.py",
        "src/dqi_decoder/field.py",
        "tests/dqi_decoder/test_sparse_syndrome.py",
        "tests/dqi_decoder/test_p033_production_field_validation.py",
        "benchmarks/dqi_decoder/benchmark_p044_fine_crossover.py",
    )
    return {
        "experiment": "P044 fine-grained DQI sparse/dense crossover",
        "created_at_utc": _utc_now(),
        "git_root": _git_output("rev-parse", "--show-toplevel"),
        "git_branch": _git_output("branch", "--show-current"),
        "git_head": _git_output("rev-parse", "HEAD"),
        "python_implementation": platform.python_implementation(),
        "python_version": sys.version,
        "os": platform.platform(),
        "machine": platform.machine(),
        "cpu": _cpu_description(),
        "physical_memory_bytes": _physical_memory_bytes(),
        "benchmark_start_time_utc": None,
        "primary_support_weights": list(PRIMARY_WEIGHTS),
        "anchor_support_weights": list(ANCHOR_WEIGHTS),
        "support_weights": list(SUPPORT_WEIGHTS),
        "batch_count": BATCH_COUNT,
        "warmups_per_method_per_weight_per_batch": WARMUPS,
        "repetitions_per_method_per_weight_per_batch": REPETITIONS,
        "workload_seed_base": WORKLOAD_SEED_BASE,
        "execution_order_seed_base": ORDER_SEED_BASE,
        "timing_clock": "time.perf_counter_ns",
        "execution_order": "deterministically shuffled and paired by repetition",
        "methods": {
            "dense_baseline": "compute_dqi_syndrome(dense_vector)",
            "sparse_core": "compute_dqi_syndrome_sparse(prebuilt_sparse_entries)",
            "conversion_only": "dense vector to sorted nonzero (position, value) entries",
            "sparse_end_to_end": "dense conversion plus compute_dqi_syndrome_sparse",
        },
        "classification": {
            "practical_effect_threshold": PRACTICAL_EFFECT,
            "sparse_practical_speedup": 1 + PRACTICAL_EFFECT,
            "dense_practical_speedup": 1 / (1 + PRACTICAL_EFFECT),
            "criteria": {
                "SPARSE CLEARLY FASTER": (
                    "95% CI lower bound > practical sparse threshold and all "
                    "five batch speedups > 1"
                ),
                "SPARSE MARGINALLY FASTER": (
                    "95% CI lower bound > 1, median speedup <= practical "
                    "threshold, and all five batch speedups > 1"
                ),
                "DENSE CLEARLY FASTER": (
                    "95% CI upper bound < reciprocal practical threshold and "
                    "all five batch speedups < 1"
                ),
                "DENSE MARGINALLY FASTER": (
                    "95% CI upper bound < 1, median speedup >= reciprocal "
                    "practical threshold, and all five batch speedups < 1"
                ),
                "NO RELIABLE DIFFERENCE": (
                    "95% CI includes 1 and median speedup is within the "
                    "practical equivalence region"
                ),
                "INCONCLUSIVE": (
                    "all remaining combinations, including mixed batch "
                    "directions or nontrivial uncertainty"
                ),
            },
        },
        "bootstrap": {
            "method": "hierarchical paired cluster bootstrap",
            "resamples": BOOTSTRAP_RESAMPLES,
            "confidence_level": CONFIDENCE_LEVEL,
            "seed": BOOTSTRAP_SEED,
            "interval": "percentile",
            "pairing": (
                "dense and sparse end-to-end timing samples at identical "
                "repetition indices within each batch and support weight"
            ),
            "resampling": (
                "for each resample, draw five batch indices with replacement; "
                "within each selected batch draw 30 repetition indices with "
                "replacement; pool paired dense and sparse samples, then take "
                "the ratio of their medians"
            ),
        },
        "source_sha256": {
            path: _sha256_file(ROOT / path)
            for path in source_paths
        },
        "failed_or_incomplete_batches": [],
    }


def _persist(path: Path, data: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temp.replace(path)


def _initialize_preflight(path: Path) -> dict[str, object]:
    if path.exists():
        raise FileExistsError(
            f"refusing to overwrite existing P044 results: {path}"
        )
    started = _utc_now()
    data: dict[str, object] = {
        "metadata": _metadata(),
        "preflight": {
            "status": "running",
            "started_at_utc": started,
            "batch_workloads": [],
            "test_commands": [
                "PYTHONPATH=src:tests/dqi_decoder python -m unittest test_sparse_syndrome",
                "PYTHONPATH=src:tests/dqi_decoder python -m unittest test_syndrome",
                "PYTHONPATH=src:tests/dqi_decoder python -m unittest test_p033_production_field_validation",
            ],
            "test_results": "passed before --preflight-only invocation",
            "oracle": (
                "tests/dqi_decoder/test_p033_production_field_validation.py:"
                "_ref_syndrome"
            ),
        },
        "batch_statuses": {
            str(index): {
                "status": "awaiting_preflight",
                "workload_seed": WORKLOAD_SEED_BASE + index,
                "execution_order_seed": ORDER_SEED_BASE + index,
            }
            for index in range(1, BATCH_COUNT + 1)
        },
        "batches": [],
        "analysis": None,
    }
    _persist(path, data)
    try:
        for batch_index in range(1, BATCH_COUNT + 1):
            workloads = _generate_workloads(batch_index)
            evidence = _validate_workloads(batch_index, workloads)
            data["preflight"]["batch_workloads"].append(evidence)
            data["batch_statuses"][str(batch_index)]["status"] = "preflight_passed"
            _persist(path, data)
            print(
                f"Preflight batch {batch_index}/5 PASS: "
                f"{len(evidence['cases'])} weights, digest "
                f"{evidence['workload_digest_sha256']}",
                flush=True,
            )
        data["preflight"]["status"] = "passed"
        data["preflight"]["completed_at_utc"] = _utc_now()
        data["metadata"]["benchmark_start_time_utc"] = _utc_now()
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


def _run_batch(
    batch_index: int,
    workloads: list[dict[str, object]],
) -> dict[str, object]:
    order_rng = random.Random(ORDER_SEED_BASE + batch_index)
    raw_by_weight: dict[str, dict[str, list[int]]] = {}
    summary_by_weight: dict[str, dict[str, object]] = {}
    started = _utc_now()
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
            f"Batch {batch_index} weight {weight} complete: "
            f"dense={dense_median / 1e6:.3f} ms, "
            f"sparse-e2e="
            f"{summaries['sparse_end_to_end']['median_ns'] / 1e6:.3f} ms",
            flush=True,
        )

    return {
        "batch_index": batch_index,
        "workload_seed": WORKLOAD_SEED_BASE + batch_index,
        "execution_order_seed": ORDER_SEED_BASE + batch_index,
        "started_at_utc": started,
        "completed_at_utc": _utc_now(),
        "workload_digest_sha256": _workload_digest(workloads),
        "benchmark_script_sha256": _sha256_file(SCRIPT_PATH),
        "environment": {
            "python_version": sys.version,
            "os": platform.platform(),
            "cpu": _cpu_description(),
            "machine": platform.machine(),
        },
        "raw_timing_samples_ns": raw_by_weight,
        "summary_by_weight": summary_by_weight,
    }


def _classify(
    median_speedup: float,
    interval: tuple[float, float],
    batch_speedups: list[float],
    practical_effect: float,
) -> str:
    low, high = interval
    sparse_threshold = 1 + practical_effect
    dense_threshold = 1 / (1 + practical_effect)
    all_sparse = all(value > 1 for value in batch_speedups)
    all_dense = all(value < 1 for value in batch_speedups)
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
    batches: list[dict[str, object]],
    weight: int,
    rng: random.Random,
) -> tuple[float, float]:
    estimates = []
    for _ in range(BOOTSTRAP_RESAMPLES):
        selected_batches = rng.choices(batches, k=BATCH_COUNT)
        dense_samples = []
        sparse_samples = []
        for batch in selected_batches:
            raw = batch["raw_timing_samples_ns"][str(weight)]
            indices = rng.choices(range(REPETITIONS), k=REPETITIONS)
            dense_samples.extend(raw["dense_baseline"][i] for i in indices)
            sparse_samples.extend(
                raw["sparse_end_to_end"][i] for i in indices
            )
        estimates.append(
            statistics.median(dense_samples)
            / statistics.median(sparse_samples)
        )
    return (
        _quantile(estimates, 0.025),
        _quantile(estimates, 0.975),
    )


def _analyze(data: dict[str, object]) -> dict[str, object]:
    batches = sorted(data["batches"], key=lambda batch: batch["batch_index"])
    if len(batches) != BATCH_COUNT:
        raise RuntimeError(
            f"analysis requires {BATCH_COUNT} completed batches, got {len(batches)}"
        )
    if any(data["batch_statuses"][str(i)]["status"] != "complete"
           for i in range(1, BATCH_COUNT + 1)):
        raise RuntimeError("analysis requires five complete batch statuses")
    rng = random.Random(BOOTSTRAP_SEED)
    per_weight = {}
    sensitivity = {}
    for weight in SUPPORT_WEIGHTS:
        method_samples = {
            method: [
                sample
                for batch in batches
                for sample in batch["raw_timing_samples_ns"][str(weight)][method]
            ]
            for method in METHODS
        }
        summaries = {
            method: _summary(method_samples[method])
            for method in METHODS
        }
        dense_median = summaries["dense_baseline"]["median_ns"]
        core_speedup = dense_median / summaries["sparse_core"]["median_ns"]
        end_speedup = (
            dense_median / summaries["sparse_end_to_end"]["median_ns"]
        )
        batch_speedups = [
            batch["summary_by_weight"][str(weight)]["methods"][
                "sparse_end_to_end_speedup"
            ]
            for batch in batches
        ]
        interval = _bootstrap_interval(batches, weight, rng)
        classification = _classify(
            end_speedup,
            interval,
            batch_speedups,
            PRACTICAL_EFFECT,
        )
        per_weight[str(weight)] = {
            "support_weight": weight,
            "support_density": weight / DQI_ERROR_SYMBOL_COUNT,
            "method_summaries_pooled_raw_samples": summaries,
            "core_speedup": core_speedup,
            "end_to_end_speedup": end_speedup,
            "per_batch_end_to_end_speedups": batch_speedups,
            "end_to_end_speedup_ci_95": list(interval),
            "classification": classification,
            "conversion_median_ns": summaries["conversion_only"]["median_ns"],
            "conversion_share_of_sparse_end_to_end_median": (
                summaries["conversion_only"]["median_ns"]
                / summaries["sparse_end_to_end"]["median_ns"]
            ),
        }
        sensitivity[str(weight)] = {
            str(threshold): _classify(
                end_speedup,
                interval,
                batch_speedups,
                threshold,
            )
            for threshold in (0.01, 0.02, 0.05)
        }
    return {
        "generated_at_utc": _utc_now(),
        "aggregation": (
            "per-method descriptive statistics pool the 150 raw observations "
            "(30 repetitions x 5 batches); batch speedups remain separate"
        ),
        "per_weight": per_weight,
        "practical_threshold_sensitivity": sensitivity,
    }


def _load(path: Path) -> dict[str, object]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["metadata"]["support_weights"] != list(SUPPORT_WEIGHTS):
        raise RuntimeError("P044 support-weight metadata mismatch")
    if data["metadata"]["source_sha256"][
        "benchmarks/dqi_decoder/benchmark_p044_fine_crossover.py"
    ] != _sha256_file(SCRIPT_PATH):
        raise RuntimeError("benchmark script hash differs from preflight")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--preflight-only", action="store_true")
    operation.add_argument("--batch-index", type=int, choices=range(1, 6))
    operation.add_argument("--analyze", action="store_true")
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output

    if args.preflight_only:
        _initialize_preflight(output)
        print(f"All five workload preflights passed and persisted to {output}")
        return 0

    data = _load(output)
    if data["preflight"]["status"] != "passed":
        raise RuntimeError("all-seed correctness preflight has not passed")

    if args.batch_index is not None:
        index = args.batch_index
        status = data["batch_statuses"][str(index)]
        if status["status"] == "complete":
            raise FileExistsError(f"batch {index} is already complete")
        if status["status"] != "preflight_passed":
            raise RuntimeError(
                f"batch {index} is not available: {status['status']}"
            )
        workloads = _generate_workloads(index)
        preflight = next(
            item
            for item in data["preflight"]["batch_workloads"]
            if item["batch_index"] == index
        )
        if _workload_digest(workloads) != preflight["workload_digest_sha256"]:
            raise RuntimeError(f"batch {index} workload changed after preflight")
        status.update({"status": "running", "started_at_utc": _utc_now()})
        _persist(output, data)
        try:
            batch = _run_batch(index, workloads)
            data["batches"].append(batch)
            data["batches"].sort(key=lambda row: row["batch_index"])
            status.update(
                {
                    "status": "complete",
                    "completed_at_utc": batch["completed_at_utc"],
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
            data["metadata"]["failed_or_incomplete_batches"].append(index)
            _persist(output, data)
            raise
        print(f"Batch {index} complete and persisted to {output}")
        return 0

    data["analysis"] = _analyze(data)
    _persist(output, data)
    print(f"Analysis recomputed and persisted to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
