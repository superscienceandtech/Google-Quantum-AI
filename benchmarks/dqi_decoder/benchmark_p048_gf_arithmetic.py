#!/usr/bin/env python3
"""Controlled GF(2^12) arithmetic optimization benchmark."""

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
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
for import_path in (str(ROOT / "src"), str(ROOT / "tests/dqi_decoder")):
    if import_path not in sys.path:
        sys.path.insert(0, import_path)

from dqi_decoder import field
from dqi_decoder import field_optimized as candidate
from dqi_decoder.full_decoder import decode_syndrome
from dqi_decoder.syndrome import compute_dqi_syndrome
import dqi_decoder.decoder as decoder_module
import dqi_decoder.error_locations as error_locations_module
import dqi_decoder.error_magnitudes as error_magnitudes_module
import dqi_decoder.full_decoder as full_decoder_module
import dqi_decoder.locator_polynomial as locator_polynomial_module
import dqi_decoder.polynomial as polynomial_module
import dqi_decoder.syndrome as syndrome_module


SCRIPT_PATH = Path(__file__).resolve()
OUTPUT_PATH = ROOT / "benchmarks/dqi_decoder/results/P048_RAW_RESULTS.json"
BATCH_COUNT = 5
WARMUPS = 3
REPETITIONS = 30
SEED = 48048
METHODS = (
    "baseline_multiply",
    "candidate_multiply",
    "baseline_square",
    "candidate_square",
    "baseline_inverse",
    "candidate_inverse",
    "baseline_syndrome",
    "candidate_syndrome",
    "baseline_decoder",
    "candidate_decoder",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _quantile(values: list[int], fraction: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    part = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * part


def _summary(samples: list[int]) -> dict[str, object]:
    median = statistics.median(samples)
    q1 = _quantile(samples, 0.25)
    q3 = _quantile(samples, 0.75)
    return {
        "sample_count": len(samples),
        "median_ns": median,
        "mean_ns": statistics.mean(samples),
        "min_ns": min(samples),
        "max_ns": max(samples),
        "q1_ns": q1,
        "q3_ns": q3,
        "iqr_ns": q3 - q1,
        "mad_ns": statistics.median(
            [abs(value - median) for value in samples]
        ),
    }


def _candidate_syndrome(error_symbols: list[int]) -> tuple[int, ...]:
    if len(error_symbols) != 4095:
        raise ValueError("candidate syndrome requires exactly 4095 symbols")
    syndromes = []
    for syndrome_index in range(70):
        evaluation_point = candidate.power(2, syndrome_index + 1)
        value = 0
        for coefficient in reversed(error_symbols):
            value = candidate.add(
                candidate.multiply(value, evaluation_point),
                coefficient,
            )
        syndromes.append(value)
    return tuple(syndromes)


def _candidate_polynomial_operations() -> tuple[object, ...]:
    left = tuple((index * 73 + 11) & 0xFFF for index in range(35))
    right = tuple((index * 149 + 29) & 0xFFF for index in range(35))
    product = [0] * (len(left) + len(right) - 1)
    for i, left_value in enumerate(left):
        for j, right_value in enumerate(right):
            product[i + j] = candidate.add(
                product[i + j],
                candidate.multiply(left_value, right_value),
            )
    return tuple(product), candidate.multiply_polynomial if hasattr(candidate, "multiply_polynomial") else ()


def _memory_info() -> dict[str, int]:
    import sys

    exp_payload = sum(sys.getsizeof(value) for value in candidate._EXP)
    log_payload = sum(sys.getsizeof(value) for value in candidate._LOG)
    return {
        "exp_tuple_bytes": sys.getsizeof(candidate._EXP),
        "log_tuple_bytes": sys.getsizeof(candidate._LOG),
        "exp_element_payload_bytes": exp_payload,
        "log_element_payload_bytes": log_payload,
        "estimated_table_payload_bytes": exp_payload + log_payload,
        "exp_entries": len(candidate._EXP),
        "log_entries": len(candidate._LOG),
    }


def _workloads() -> dict[str, object]:
    rng = random.Random(SEED)
    multiply_pairs = [
        (rng.randrange(field.FIELD_SIZE), rng.randrange(field.FIELD_SIZE))
        for _ in range(4096)
    ]
    inverse_values = [
        rng.randrange(1, field.FIELD_SIZE)
        for _ in range(256)
    ]
    dense = [0] * 4095
    for position in rng.sample(range(4095), 35):
        dense[position] = rng.randrange(1, field.FIELD_SIZE)
    decoder_patterns = []
    for weight in (1, 2, 17, 35):
        positions = sorted(rng.sample(range(4095), weight))
        entries = [
            (position, rng.randrange(1, field.FIELD_SIZE))
            for position in positions
        ]
        errors = [0] * 4095
        for position, value in entries:
            errors[position] = value
        syndrome = compute_dqi_syndrome(errors)
        decoder_patterns.append(
            {
                "weight": weight,
                "syndrome": syndrome,
            }
        )
    return {
        "multiply_pairs": multiply_pairs,
        "inverse_values": inverse_values,
        "dense_syndrome": dense,
        "decoder_patterns": decoder_patterns,
    }


def _baseline_multiply_batch(pairs: list[tuple[int, int]]) -> int:
    checksum = 0
    for left, right in pairs:
        checksum ^= field.multiply(left, right)
    return checksum


def _candidate_multiply_batch(pairs: list[tuple[int, int]]) -> int:
    checksum = 0
    for left, right in pairs:
        checksum ^= candidate.multiply(left, right)
    return checksum


def _baseline_square_batch(values: list[int]) -> int:
    checksum = 0
    for value in values:
        checksum ^= field.multiply(value, value)
    return checksum


def _candidate_square_batch(values: list[int]) -> int:
    checksum = 0
    for value in values:
        checksum ^= candidate.square(value)
    return checksum


def _baseline_inverse_batch(values: list[int]) -> int:
    checksum = 0
    for value in values:
        checksum ^= field.inverse(value)
    return checksum


def _candidate_inverse_batch(values: list[int]) -> int:
    checksum = 0
    for value in values:
        checksum ^= candidate.inverse(value)
    return checksum


_ORIGINALS: dict[str, object] | None = None


def _patch_candidate_field_operations() -> dict[str, object]:
    patches = []
    for module in (
        syndrome_module,
        polynomial_module,
        decoder_module,
        full_decoder_module,
        error_locations_module,
        error_magnitudes_module,
        locator_polynomial_module,
    ):
        for name in ("add", "multiply", "inverse", "power", "validate_element"):
            if hasattr(module, name):
                patches.append((module, name, getattr(module, name)))
                setattr(module, name, getattr(candidate, name))
    return {"patches": patches}


def _restore_field_operations(state: dict[str, object]) -> None:
    for module, name, original in state["patches"]:
        setattr(module, name, original)


def _baseline_decoder_batch(patterns: list[dict[str, object]]) -> tuple[object, ...]:
    return tuple(decode_syndrome(pattern["syndrome"]) for pattern in patterns)


def _candidate_decoder_batch(patterns: list[dict[str, object]]) -> tuple[object, ...]:
    state = _patch_candidate_field_operations()
    try:
        return tuple(decode_syndrome(pattern["syndrome"]) for pattern in patterns)
    finally:
        _restore_field_operations(state)


def _cold_import_samples() -> dict[str, list[int]]:
    baseline = []
    candidate_samples = []
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    for module_name, destination in (
        ("dqi_decoder.field", baseline),
        ("dqi_decoder.field_optimized", candidate_samples),
    ):
        for _ in range(REPETITIONS):
            start = time.perf_counter_ns()
            subprocess.run(
                [
                    sys.executable,
                    "-c",
                    f"import {module_name}",
                ],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )
            destination.append(time.perf_counter_ns() - start)
    return {
        "baseline_field_import_ns": baseline,
        "candidate_field_import_ns": candidate_samples,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output

    workloads = _workloads()
    rng = random.Random(SEED + 1)
    raw: dict[str, dict[str, list[int]]] = {
        method: {"samples_ns": []}
        for method in METHODS
    }
    cold = _cold_import_samples()

    calls = {
        "baseline_multiply": lambda: _baseline_multiply_batch(workloads["multiply_pairs"]),
        "candidate_multiply": lambda: _candidate_multiply_batch(workloads["multiply_pairs"]),
        "baseline_square": lambda: _baseline_square_batch(workloads["inverse_values"]),
        "candidate_square": lambda: _candidate_square_batch(workloads["inverse_values"]),
        "baseline_inverse": lambda: _baseline_inverse_batch(workloads["inverse_values"]),
        "candidate_inverse": lambda: _candidate_inverse_batch(workloads["inverse_values"]),
        "baseline_syndrome": lambda: compute_dqi_syndrome(workloads["dense_syndrome"]),
        "candidate_syndrome": lambda: _candidate_syndrome(workloads["dense_syndrome"]),
        "baseline_decoder": lambda: _baseline_decoder_batch(workloads["decoder_patterns"]),
        "candidate_decoder": lambda: _candidate_decoder_batch(workloads["decoder_patterns"]),
    }

    for batch_index in range(1, BATCH_COUNT + 1):
        batch_raw = {method: [] for method in METHODS}
        for _ in range(WARMUPS):
            order = list(METHODS)
            rng.shuffle(order)
            for method in order:
                calls[method]()
        for _ in range(REPETITIONS):
            order = list(METHODS)
            rng.shuffle(order)
            for method in order:
                start = time.perf_counter_ns()
                calls[method]()
                batch_raw[method].append(time.perf_counter_ns() - start)
        for method in METHODS:
            raw[method].setdefault("batches", {}).setdefault(
                str(batch_index),
                batch_raw[method],
            )
            raw[method]["samples_ns"].extend(batch_raw[method])

    method_summaries = {
        method: _summary(raw[method]["samples_ns"])
        for method in METHODS
    }
    speedups = {}
    for baseline, candidate_method in (
        ("baseline_multiply", "candidate_multiply"),
        ("baseline_square", "candidate_square"),
        ("baseline_inverse", "candidate_inverse"),
        ("baseline_syndrome", "candidate_syndrome"),
        ("baseline_decoder", "candidate_decoder"),
    ):
        speedups[candidate_method] = (
            method_summaries[baseline]["median_ns"]
            / method_summaries[candidate_method]["median_ns"]
        )

    baseline_decoder = _baseline_decoder_batch(workloads["decoder_patterns"])
    candidate_decoder = _candidate_decoder_batch(workloads["decoder_patterns"])
    decoder_equal = baseline_decoder == candidate_decoder

    data = {
        "metadata": {
            "experiment": "P048 GF(2^12) arithmetic optimization",
            "created_at_utc": _utc_now(),
            "git_root": ROOT.as_posix(),
            "git_branch": subprocess.check_output(
                ["git", "branch", "--show-current"],
                cwd=ROOT,
                text=True,
            ).strip(),
            "git_head": subprocess.check_output(
                ["git", "rev-parse", "HEAD"],
                cwd=ROOT,
                text=True,
            ).strip(),
            "python_version": sys.version,
            "python_implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "cpu": platform.processor(),
            "warmups": WARMUPS,
            "repetitions": REPETITIONS,
            "batches": BATCH_COUNT,
            "seed": SEED,
            "timing_clock": "time.perf_counter_ns",
            "candidate_module_sha256": _sha256_file(
                ROOT / "src/dqi_decoder/field_optimized.py"
            ),
            "baseline_field_sha256": _sha256_file(
                ROOT / "src/dqi_decoder/field.py"
            ),
            "benchmark_script_sha256": _sha256_file(SCRIPT_PATH),
            "memory": _memory_info(),
            "workload": {
                "multiply_pairs": 4096,
                "square_values": 256,
                "inverse_values": 256,
                "dense_syndrome_symbols": 4095,
                "decoder_weights": [1, 2, 17, 35],
            },
        },
        "cold_initialization": {
            "baseline_field_import_ns": cold["baseline_field_import_ns"],
            "candidate_field_import_ns": cold["candidate_field_import_ns"],
            "baseline_field_import_summary": _summary(
                cold["baseline_field_import_ns"]
            ),
            "candidate_field_import_summary": _summary(
                cold["candidate_field_import_ns"]
            ),
        },
        "raw_timings_ns": raw,
        "method_summaries": method_summaries,
        "candidate_speedups": speedups,
        "end_to_end": {
            "decoder_patterns": workloads["decoder_patterns"],
            "baseline_decoder_results": [
                result.__dict__ for result in baseline_decoder
            ],
            "candidate_decoder_results": [
                result.__dict__ for result in candidate_decoder
            ],
            "decoder_results_equal": decoder_equal,
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "method_summaries": method_summaries,
        "candidate_speedups": speedups,
        "decoder_results_equal": decoder_equal,
        "output": str(output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
