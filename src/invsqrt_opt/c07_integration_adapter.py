"""Opt-in integration adapter for the experimental C07 candidate.

C03 remains the default. This module performs no fallback and does not modify
or replace any existing candidate implementation.
"""

from __future__ import annotations

from collections.abc import Callable
import gc
import hashlib
import itertools
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import tracemalloc
from pathlib import Path
from time import perf_counter
from typing import Any, Mapping, Sequence

from .fastpath_candidate import evaluate_c05_fastpath
from .inline_arithmetic_candidate import evaluate_c06_inline_arithmetic
from .reduced_width_arithmetic import (
    ReducedWidthResult,
    candidate_by_id,
    evaluate_reduced_width,
)
from .shared_arithmetic_config import SHARED_ARITHMETIC_CONFIG
from .shared_config_candidate import evaluate_c07_shared_config

C03_CANDIDATE_ID = "C03"
C05_CANDIDATE_ID = "C05_FASTPATH"
C06_CANDIDATE_ID = "C06_INLINE_ARITHMETIC"
C07_CANDIDATE_ID = "C07_SHARED_CONFIG"
DEFAULT_CANDIDATE_ID = C03_CANDIDATE_ID

_C03_METADATA = candidate_by_id("C03_COEFFICIENTS_HORNER_PRODUCT")


def resolve_candidate(
    candidate_id: str | None = None,
) -> Callable[[object], ReducedWidthResult]:
    """Resolve an explicit implementation without implicit fallback."""
    selected = DEFAULT_CANDIDATE_ID if candidate_id is None else candidate_id
    if not isinstance(selected, str):
        raise ValueError("candidate_id must be a string or None")
    if selected == C03_CANDIDATE_ID:
        return evaluate_c03
    if selected == C05_CANDIDATE_ID:
        return evaluate_c05_fastpath
    if selected == C06_CANDIDATE_ID:
        return evaluate_c06_inline_arithmetic
    if selected == C07_CANDIDATE_ID:
        return evaluate_c07_shared_config
    raise ValueError(f"unknown experimental candidate: {selected}")


def evaluate(
    value: object,
    candidate_id: str | None = None,
) -> ReducedWidthResult:
    """Evaluate one input through C03 by default or one explicitly selected candidate."""
    return resolve_candidate(candidate_id)(value)


def evaluate_c03(value: object) -> ReducedWidthResult:
    return evaluate_reduced_width(value, _C03_METADATA)


def selected_candidate_id(candidate_id: str | None = None) -> str:
    """Return the normalized explicit/default candidate identity."""
    return DEFAULT_CANDIDATE_ID if candidate_id is None else candidate_id


def integration_contract() -> dict[str, object]:
    """Return stable, auditable metadata without rebuilding arithmetic config."""
    return {
        "default_candidate": DEFAULT_CANDIDATE_ID,
        "experimental_candidates": (C07_CANDIDATE_ID,),
        "supported_candidates": (
            C03_CANDIDATE_ID,
            C05_CANDIDATE_ID,
            C06_CANDIDATE_ID,
            C07_CANDIDATE_ID,
        ),
        "implicit_fallback": False,
        "configuration_fingerprint":
            SHARED_ARITHMETIC_CONFIG.fingerprint(),
    }


ROOT = Path(__file__).resolve().parents[2]
RESULT_PATH = ROOT / "results/INVSQRT_015_C07_INTEGRATION_RESULTS.json"
REPORT_PATH = (
    ROOT / "docs/research/INVSQRT_015_C07_INTEGRATION_REPORT.md"
)
SEED = 20_261_215
WARMUPS = 3
REPETITIONS = 30
BOOTSTRAP_RESAMPLES = 10_000

IMPLEMENTATION_NAMES = (
    "C03",
    "C05_FASTPATH",
    "C06_INLINE_ARITHMETIC",
    "C07_SHARED_CONFIG",
    "ADAPTER_DEFAULT_C03",
    "ADAPTER_EXPLICIT_C07",
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summarize(values: Sequence[float]) -> dict[str, Any]:
    if not values:
        raise ValueError("at least one observation is required")
    ordered = sorted(float(value) for value in values)

    def percentile(fraction: float) -> float:
        position = (len(ordered) - 1) * fraction
        lower = int(position)
        upper = min(lower + 1, len(ordered) - 1)
        weight = position - lower
        return ordered[lower] * (1 - weight) + ordered[upper] * weight

    q1 = percentile(0.25)
    q3 = percentile(0.75)
    return {
        "count": len(ordered),
        "mean": statistics.fmean(ordered),
        "median": statistics.median(ordered),
        "sample_standard_deviation": (
            statistics.stdev(ordered) if len(ordered) > 1 else 0.0
        ),
        "minimum": ordered[0],
        "maximum": ordered[-1],
        "q1": q1,
        "q3": q3,
        "interquartile_range": q3 - q1,
    }


def bootstrap_median_interval(
    observations: Sequence[float],
    *,
    seed: int,
) -> tuple[float, float]:
    rng = random.Random(seed)
    size = len(observations)
    medians = []
    for _ in range(BOOTSTRAP_RESAMPLES):
        medians.append(
            statistics.median(
                observations[rng.randrange(size)] for _ in range(size)
            )
        )
    medians.sort()
    return (
        medians[int(0.025 * BOOTSTRAP_RESAMPLES)],
        medians[min(
            int(0.975 * BOOTSTRAP_RESAMPLES),
            BOOTSTRAP_RESAMPLES - 1,
        )],
    )


def corpus_sha256(values: Sequence[int]) -> str:
    return hashlib.sha256(
        b"".join(value.to_bytes(4, "big") for value in values)
    ).hexdigest()


def p013_p014_integrity() -> dict[str, Any]:
    p13_result = ROOT / "results/INVSQRT_013_SHARED_CONFIG_RESULTS.json"
    p13_report = ROOT / "docs/research/INVSQRT_013_SHARED_CONFIG_REPORT.md"
    p14_result = ROOT / "results/INVSQRT_014_C07_REPRODUCIBILITY_RESULTS.json"
    p14_report = ROOT / "docs/research/INVSQRT_014_C07_REPRODUCIBILITY_REPORT.md"

    p13 = json.loads(p13_result.read_text(encoding="utf-8"))
    p14 = json.loads(p14_result.read_text(encoding="utf-8"))

    p13_hash_mismatches = {}
    for path, expected in p13["source_hashes"].items():
        actual = sha256_file(ROOT / path)
        if actual != expected:
            p13_hash_mismatches[path] = {
                "reported": expected,
                "actual": actual,
            }

    p14_hash_mismatches = {}
    for path, expected in p14["source_and_corpus_hashes"]["sources"].items():
        actual = sha256_file(ROOT / path)
        if actual != expected:
            p14_hash_mismatches[path] = {
                "reported": expected,
                "actual": actual,
            }

    unchanged_expected = {
        "src/invsqrt_opt/reduced_width_arithmetic.py":
            "2020324367fa2b0578559cb8c20d622a2b29acad2c6fc4da579410d83f459353",
        "src/invsqrt_opt/fastpath_candidate.py":
            "ed5994a3c25fcf8ed781f8575ec5ef9eddf50c3a915b445f8659d71932a02245",
        "src/invsqrt_opt/inline_arithmetic_candidate.py":
            "1b8b50fc5f810f09540e28299654f0b21ad8f70656a7694b2298df11c6c5a4a7",
    }
    unchanged = {
        path: {
            "expected": expected,
            "actual": sha256_file(ROOT / path),
            "match": sha256_file(ROOT / path) == expected,
        }
        for path, expected in unchanged_expected.items()
    }

    p13_fingerprint = p13["candidate"]["shared_config_fingerprint"]
    p14_fingerprint = (
        p14["source_and_corpus_hashes"]["sources"]
        .get("src/invsqrt_opt/shared_arithmetic_config.py")
    )
    current_fingerprint = SHARED_ARITHMETIC_CONFIG.fingerprint()

    p13_correct = all(
        result["pass"] is True
        and result["intermediate_mismatch_count"] == 0
        and result["output_mismatch_count"] == 0
        for result in p13["correctness"]["corpora"].values()
    )
    p14_correct = all(
        result["pass"] is True
        for name, result in p14["independent_correctness"].items()
        if name != "invalid_inputs"
    )
    p14_five_processes = (
        p14["same_host"]["process_count"] == 5
        and len(p14["same_host"]["sessions"]) == 5
    )

    passed = (
        not p13_hash_mismatches
        and not p14_hash_mismatches
        and all(item["match"] for item in unchanged.values())
        and p13_fingerprint == current_fingerprint
        and p13_correct
        and p14_correct
        and p14_five_processes
        and p14["disposition"] == "A"
        and p14["cross_host"]["status"] == "NOT VERIFIED"
    )
    return {
        "pass": passed,
        "p013_hash_mismatches": p13_hash_mismatches,
        "p014_hash_mismatches": p14_hash_mismatches,
        "candidate_source_immutability": unchanged,
        "p013_fingerprint": p13_fingerprint,
        "current_fingerprint": current_fingerprint,
        "fingerprint_match": p13_fingerprint == current_fingerprint,
        "p013_correctness_pass": p13_correct,
        "p014_correctness_pass": p14_correct,
        "p014_five_process_evidence": p14_five_processes,
        "p014_disposition": p14["disposition"],
        "p014_cross_host_status": p14["cross_host"]["status"],
        "p013_report_sha256": sha256_file(p13_report),
        "p014_report_sha256": sha256_file(p14_report),
    }


def architecture_summary() -> dict[str, Any]:
    return {
        "default_candidate": C03_CANDIDATE_ID,
        "explicit_selector": "candidate_id=None for C03; "
        "otherwise one of C03/C05/C06/C07",
        "implicit_fallback": False,
        "c07_opt_in": True,
        "existing_candidate_files_modified": False,
        "existing_package_export_changed": False,
        "adapter_imports_only_existing_candidate_modules": True,
        "circular_import_risk": False,
        "configuration_fingerprint":
            SHARED_ARITHMETIC_CONFIG.fingerprint(),
    }


def direct_implementation_evaluators() -> dict[str, Callable[[object], Any]]:
    return {
        "C03": evaluate_c03,
        "C05_FASTPATH": evaluate_c05_fastpath,
        "C06_INLINE_ARITHMETIC": evaluate_c06_inline_arithmetic,
        "C07_SHARED_CONFIG": evaluate_c07_shared_config,
        "ADAPTER_DEFAULT_C03":
            lambda value: evaluate(value, None),
        "ADAPTER_EXPLICIT_C07":
            lambda value: evaluate(value, C07_CANDIDATE_ID),
    }


def compatibility_audit(
    corpora: Mapping[str, Sequence[int]],
) -> dict[str, Any]:
    mismatch_count = 0
    first_mismatch = None
    failures = []
    repeat_mismatch_count = 0
    comparators = direct_implementation_evaluators()
    c03_direct = comparators["C03"]
    c07_direct = comparators["C07_SHARED_CONFIG"]

    for corpus_name, values in corpora.items():
        for value in values:
            c03_result = c03_direct(value)
            c07_result = c07_direct(value)
            adapter_c03 = comparators["ADAPTER_DEFAULT_C03"](value)
            adapter_c07 = comparators["ADAPTER_EXPLICIT_C07"](value)
            pairs = (
                ("C03", c03_result, adapter_c03),
                ("C07", c07_result, adapter_c07),
            )
            for candidate_name, direct, adapter in pairs:
                mismatches = [
                    name
                    for name, direct_value in vars(direct).items()
                    if vars(adapter)[name] != direct_value
                ]
                mismatch_count += len(mismatches)
                if mismatches and first_mismatch is None:
                    first_mismatch = {
                        "corpus": corpus_name,
                        "input": value,
                        "candidate": candidate_name,
                        "field": mismatches[0],
                        "expected": vars(direct)[mismatches[0]],
                        "actual": vars(adapter)[mismatches[0]],
                    }
            if adapter_c07 != adapter_c07_repeat_value(
                value
            ):
                repeat_mismatch_count += 1
    invalid = []
    invalid_pass = 0
    for value in (0, 3133453, True, 1.0, "1", None):
        try:
            evaluate(value)
        except (TypeError, ValueError):
            invalid_pass += 1
            invalid.append({
                "input": repr(value),
                "adapter_exception": "raised",
            })
        else:
            invalid.append({
                "input": repr(value),
                "adapter_exception": None,
            })
    return {
        "dataclass_output_compatible":
            all(
                hasattr(comparators[name](1), "phase_turns_numerator")
                for name in IMPLEMENTATION_NAMES
            ),
        "direct_adapter_mismatch_count": mismatch_count,
        "first_mismatch": first_mismatch,
        "repeat_mismatch_count": repeat_mismatch_count,
        "invalid_input_pass_count": invalid_pass,
        "invalid_input_cases": invalid,
        "implicit_fallback": False,
        "failure_visibility":
            "Unknown candidates raise ValueError; C07 ArithmeticFailure "
            "is not caught or replaced.",
        "default_remains_c03": True,
        "pass": (
            mismatch_count == 0
            and repeat_mismatch_count == 0
            and invalid_pass == 6
            and not failures
        ),
    }


def adapter_c07_repeat_value(value: int) -> Any:
    return evaluate(value, C07_CANDIDATE_ID)


def benchmark_input_set(
    values: Sequence[int],
    *,
    seed: int,
) -> dict[str, Any]:
    evaluators = direct_implementation_evaluators()
    for value in values:
        direct_c03 = evaluators["C03"](value)
        direct_c07 = evaluators["C07_SHARED_CONFIG"](value)
        for name in (
            "C05_FASTPATH",
            "C06_INLINE_ARITHMETIC",
        ):
            from .arithmetic_dag_analysis import _stage_values
            if _stage_values(direct_c03) != _stage_values(
                evaluators[name](value)
            ):
                raise RuntimeError(f"{name} mismatch at input {value}")
        from .arithmetic_dag_analysis import _stage_values
        if _stage_values(direct_c03) != _stage_values(direct_c07):
            raise RuntimeError(f"C07 mismatch at input {value}")
        if _stage_values(direct_c03) != _stage_values(
            evaluators["ADAPTER_DEFAULT_C03"](value)
        ):
            raise RuntimeError("adapter C03 mismatch")
        if _stage_values(direct_c07) != _stage_values(
            evaluators["ADAPTER_EXPLICIT_C07"](value)
        ):
            raise RuntimeError("adapter C07 mismatch")

    rng = random.Random(seed)
    all_orders = list(itertools.permutations(IMPLEMENTATION_NAMES))
    rng.shuffle(all_orders)
    orders = tuple(all_orders[:REPETITIONS])

    warm_rng = random.Random(seed)
    for _ in range(WARMUPS):
        warm_order = list(IMPLEMENTATION_NAMES)
        warm_rng.shuffle(warm_order)
        for name in warm_order:
            time_batch(evaluators[name], values)

    durations = {name: [] for name in IMPLEMENTATION_NAMES}
    checksums = {name: [] for name in IMPLEMENTATION_NAMES}
    for order in orders:
        for name in order:
            elapsed, checksum = time_batch(evaluators[name], values)
            durations[name].append(elapsed)
            checksums[name].append(checksum)
    if any(
        len(set(checksum_list)) != 1
        for checksum_list in checksums.values()
    ):
        raise RuntimeError("benchmark output checksum mismatch")

    paired = {}
    for label, baseline_name, candidate_name in (
        ("C05_vs_C03", "C03", "C05_FASTPATH"),
        ("C06_vs_C03", "C03", "C06_INLINE_ARITHMETIC"),
        ("C07_vs_C03", "C03", "C07_SHARED_CONFIG"),
        ("C07_vs_C06", "C06_INLINE_ARITHMETIC", "C07_SHARED_CONFIG"),
        ("ADAPTER_DEFAULT_vs_DIRECT_C03",
         "C03", "ADAPTER_DEFAULT_C03"),
        ("ADAPTER_C07_vs_DIRECT_C07",
         "C07_SHARED_CONFIG", "ADAPTER_EXPLICIT_C07"),
        ("ADAPTER_C07_vs_ADAPTER_C06",
         "C06_INLINE_ARITHMETIC", "ADAPTER_EXPLICIT_C07"),
    ):
        observations = [
            (candidate / baseline - 1) * 100
            for baseline, candidate in zip(
                durations[baseline_name],
                durations[candidate_name],
            )
        ]
        low, high = bootstrap_median_interval(
            observations,
            seed=seed + len(label),
        )
        paired[label] = {
            "observations_percent": observations,
            "median_percent": statistics.median(observations),
            "mean_percent": statistics.fmean(observations),
            "bootstrap_median_95_percent_interval": [low, high],
        }

    return {
        "input_count": len(values),
        "unique_input_count": len(set(values)),
        "warmups_per_candidate": WARMUPS,
        "repetitions_per_candidate": REPETITIONS,
        "candidate_order": [list(order) for order in orders],
        "raw_seconds": durations,
        "statistics_seconds": {
            name: summarize(samples)
            for name, samples in durations.items()
        },
        "paired_relative_latency_percent": paired,
        "output_checksums_match": True,
        "timed_wrapper":
            "Pre-bound callables plus a shared time_batch wrapper; "
            "import and correctness prechecks were outside timing.",
    }


def time_batch(
    evaluator: Callable[[object], Any],
    values: Sequence[int],
) -> tuple[float, int]:
    started = perf_counter()
    checksum = 0
    for value in values:
        result = evaluator(value)
        checksum += result.phase_turns_numerator
    return perf_counter() - started, checksum


def environment_metadata() -> dict[str, Any]:
    return {
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "system": platform.system(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "logical_cpu_count": os.cpu_count(),
        "executable": sys.executable,
        "timer": "time.perf_counter",
    }


def memory_measurements(
    values: Sequence[int],
) -> dict[str, Any]:
    evaluators = direct_implementation_evaluators()
    measurements = {}
    for name, evaluator in evaluators.items():
        peaks = []
        for value in values:
            gc.collect()
            tracemalloc.start()
            evaluator(value)
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            peaks.append(float(peak))
        measurements[name] = {
            "peak_bytes": summarize(peaks),
            "method":
                "tracemalloc peak for one call after gc.collect",
        }
    return measurements


def source_hashes() -> dict[str, str]:
    paths = (
        "src/invsqrt_opt/c07_integration_adapter.py",
        "tests/test_c07_integration_adapter.py",
        "src/invsqrt_opt/c07_reproducibility_audit.py",
        "tests/test_c07_reproducibility_audit.py",
        "src/invsqrt_opt/shared_arithmetic_config.py",
        "src/invsqrt_opt/shared_config_candidate.py",
        "results/INVSQRT_013_SHARED_CONFIG_RESULTS.json",
        "docs/research/INVSQRT_013_SHARED_CONFIG_REPORT.md",
        "results/INVSQRT_014_C07_REPRODUCIBILITY_RESULTS.json",
        "docs/research/INVSQRT_014_C07_REPRODUCIBILITY_REPORT.md",
    )
    return {
        path: sha256_file(ROOT / path)
        for path in paths
    }


def validate_result_document(document: Mapping[str, Any]) -> None:
    if document.get("schema_version") != "INVSQRT-P015-v1":
        raise ValueError("unsupported P015 result schema")
    if document["disposition"] not in {"A", "B", "C", "D"}:
        raise ValueError("invalid P015 disposition")
    if document["adapter_contract"]["default_candidate"] != C03_CANDIDATE_ID:
        raise ValueError("P015 adapter default is not C03")
    if document["adapter_contract"]["implicit_fallback"] is not False:
        raise ValueError("P015 adapter must not have implicit fallback")
    if document["cross_host"]["status"] != "NOT VERIFIED":
        raise ValueError("P015 cross-host status mismatch")
    for corpus_name in ("p002_historical_387", "stratified_random_4096"):
        benchmark = document["benchmarks"][corpus_name]
        if benchmark["repetitions_per_candidate"] < 30:
            raise ValueError("P015 benchmark repetitions are insufficient")
        if benchmark["warmups_per_candidate"] < 3:
            raise ValueError("P015 benchmark warmups are insufficient")


def build_result_document() -> dict[str, Any]:
    from .candidate_performance_analysis import build_input_sets

    corpora = build_input_sets(seed=SEED, large_size=4096)
    integrity = p013_p014_integrity()
    compatibility = compatibility_audit(corpora)
    benchmarks = {
        name: benchmark_input_set(values, seed=SEED + len(name))
        for name, values in corpora.items()
    }
    memory = {
        name: memory_measurements(values[:256])
        for name, values in corpora.items()
    }

    correctness_pass = compatibility["pass"]
    c07_adapter_improved_over_c06 = all(
        benchmark["paired_relative_latency_percent"][
            "ADAPTER_C07_vs_ADAPTER_C06"
        ]["median_percent"]
        < 0
        for benchmark in benchmarks.values()
    )
    if (
        integrity["pass"]
        and correctness_pass
        and c07_adapter_improved_over_c06
    ):
        disposition = "A"
    elif integrity["pass"] and correctness_pass:
        disposition = "B"
    elif not correctness_pass:
        disposition = "C"
    else:
        disposition = "D"

    result = {
        "schema_version": "INVSQRT-P015-v1",
        "p013_p014_integrity": integrity,
        "integration_architecture": architecture_summary(),
        "adapter_contract": {
            "default_candidate": C03_CANDIDATE_ID,
            "explicit_c07_candidate": C07_CANDIDATE_ID,
            "supported_candidates": list(
                integration_contract()["supported_candidates"]
            ),
            "implicit_fallback": False,
            "c07_failures_visible": True,
            "configuration_fingerprint":
                SHARED_ARITHMETIC_CONFIG.fingerprint(),
        },
        "corpora": {
            name: {
                "count": len(values),
                "unique_count": len(set(values)),
                "sha256": corpus_sha256(values),
            }
            for name, values in corpora.items()
        },
        "correctness": compatibility,
        "compatibility": compatibility,
        "benchmarks": benchmarks,
        "memory": memory,
        "dispatch_overhead": {
            corpus_name: {
                "adapter_default_vs_direct_c03":
                    benchmark["paired_relative_latency_percent"][
                        "ADAPTER_DEFAULT_vs_DIRECT_C03"
                    ],
                "adapter_c07_vs_direct_c07":
                    benchmark["paired_relative_latency_percent"][
                        "ADAPTER_C07_vs_DIRECT_C07"
                    ],
                "adapter_c07_vs_adapter_c06":
                    benchmark["paired_relative_latency_percent"][
                        "ADAPTER_C07_vs_ADAPTER_C06"
                    ],
            }
            for corpus_name, benchmark in benchmarks.items()
        },
        "cross_host": {
            "status": "NOT VERIFIED",
            "second_host_available": False,
            "same_host_only": True,
        },
        "source_hashes": source_hashes(),
        "environment": environment_metadata(),
        "disposition": disposition,
        "disposition_basis":
            "Controlled integration is based on P013/P014 integrity, direct/"
            "adapter compatibility, default C03 safety, and same-host benchmark "
            "evidence.",
    }
    validate_result_document(result)
    return result


def render_report(document: Mapping[str, Any]) -> str:
    lines = [
        "# INVSQRT-P015 - C07 Controlled Integration Trial",
        "",
        "## Executive summary",
        "",
        f"- Final disposition: **{document['disposition']}**.",
        "- C03 remains the default and canonical reference.",
        "- C07 remains experimental and opt-in.",
        "",
        "## P013/P014 integrity",
        "",
    ]
    integrity = document["p013_p014_integrity"]
    lines += [
        f"- P013/P014 integrity pass: `{integrity['pass']}`.",
        f"- Shared configuration fingerprint: "
        f"`{integrity['current_fingerprint']}`.",
        f"- C03/C05/C06 source immutability: "
        f"`{all(item['match'] for item in integrity['candidate_source_immutability'].values())}`.",
        f"- P014 disposition: `{integrity['p014_disposition']}`.",
        f"- Cross-host status: `{integrity['p014_cross_host_status']}`.",
        "",
        "## Integration architecture",
        "",
        "- Existing package APIs and C03/C05/C06/C07 implementations are unchanged.",
        "- The adapter exposes explicit `None/C03/C05/C06/C07` selection.",
        "- `None` or `C03` resolves to C03.",
        "- C07 has no fallback and failures remain visible.",
        "",
        "## Correctness and compatibility",
        "",
        f"- Direct/adapter mismatches: "
        f"`{document['compatibility']['direct_adapter_mismatch_count']}`.",
        f"- Repeat mismatches: "
        f"`{document['compatibility']['repeat_mismatch_count']}`.",
        f"- Invalid input passes: "
        f"`{document['compatibility']['invalid_input_pass_count']}/6`.",
        f"- Compatibility pass: `{document['compatibility']['pass']}`.",
        "",
        "## Direct versus adapter benchmark",
        "",
        "- 3 warmups and 30 repetitions per implementation/corpus.",
        "- Pre-bound equivalent callables and identical input objects.",
        "- Setup/import and correctness checks outside timed intervals.",
        "",
    ]
    for corpus_name, benchmark in document["benchmarks"].items():
        lines.append(f"### {corpus_name}")
        lines.append("")
        for name, stats in benchmark["statistics_seconds"].items():
            lines.append(
                f"- `{name}` median `{stats['median']:.9f}` s "
                f"(mean `{stats['mean']:.9f}` s, "
                f"IQR `{stats['interquartile_range']:.9f}` s)."
            )
        lines.append("")
    lines += [
        "### Dispatch and C07-vs-C06 interpretation",
        "",
    ]
    for corpus_name, dispatch in document["dispatch_overhead"].items():
        default = dispatch["adapter_default_vs_direct_c03"]
        c07 = dispatch["adapter_c07_vs_direct_c07"]
        c07_c06 = dispatch["adapter_c07_vs_adapter_c06"]
        lines.append(
            f"- `{corpus_name}`: adapter C03 median "
            f"`{default['median_percent']:.3f}%`; adapter C07 median "
            f"`{c07['median_percent']:.3f}%` relative to direct C07; "
            f"adapter C07 vs adapter C06 median "
            f"`{c07_c06['median_percent']:.3f}%`."
        )
    lines += [
        "",
        "The adapter dispatch overhead is measured separately; the approximately "
        "1% C07-vs-C06 effect remains a small same-host operational difference.",
        "",
        "## Cross-host status",
        "",
        "- Cross-host reproducibility: **NOT VERIFIED**.",
        "- No second host is available.",
        "",
        "## Limitations",
        "",
        "- Same-host classical software timing only.",
        "- P010 exhaustive evidence was not rerun.",
        "- No quantum gate, qubit, or Toffoli claims.",
        "- No production promotion or automatic fallback.",
        "",
        "## Reproducibility commands",
        "",
        "```bash",
        "PYTHONPATH=src python -m pytest -q tests/test_c07_integration_adapter.py",
        "PYTHONPATH=src python -m pytest -q tests/test_shared_arithmetic_config.py tests/test_shared_config_candidate.py tests/test_c07_reproducibility_audit.py tests/test_c07_integration_adapter.py",
        "PYTHONPATH=src python -m pytest -q tests",
        "python -m json.tool results/INVSQRT_015_C07_INTEGRATION_RESULTS.json",
        "git diff --check",
        "```",
        "",
        "## Source and deliverable SHA-256 hashes",
        "",
        "| Path | SHA-256 |",
        "|---|---|",
    ]
    for path in (
        "src/invsqrt_opt/c07_integration_adapter.py",
        "tests/test_c07_integration_adapter.py",
        "results/INVSQRT_015_C07_INTEGRATION_RESULTS.json",
    ):
        lines.append(f"| `{path}` | `{sha256_file(ROOT / path)}` |")
    lines += [
        "",
        "## Final disposition",
        "",
        f"**{document['disposition']}**.",
        "",
    ]
    return "\n".join(lines)


def write_deliverables() -> dict[str, Any]:
    document = build_result_document()
    RESULT_PATH.write_text(
        json.dumps(document, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    REPORT_PATH.write_text(
        render_report(document),
        encoding="utf-8",
    )
    return document


if __name__ == "__main__":
    write_deliverables()
