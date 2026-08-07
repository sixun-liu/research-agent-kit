#!/usr/bin/env python3
"""Attach read-only telemetry to an existing process without controlling it."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import signal
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import psutil
except ImportError as exc:  # pragma: no cover - exercised only without the optional dependency.
    raise SystemExit("efficiency monitoring requires the optional 'psutil' package") from exc


FIELDS = (
    "timestamp_utc",
    "elapsed_s",
    "label",
    "target_pid",
    "target_alive",
    "phase",
    "gpu_index",
    "gpu_name",
    "gpu_uuid",
    "gpu_driver",
    "gpu_compute_util_pct",
    "gpu_memory_controller_util_pct",
    "gpu_memory_used_mib",
    "gpu_memory_total_mib",
    "process_gpu_memory_mib",
    "power_w",
    "temperature_c",
    "process_cpu_pct",
    "process_rss_gib",
    "system_cpu_pct",
    "system_ram_used_gib",
    "sample_duration_s",
    "monitor_cpu_pct",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def number(value: str) -> float | None:
    value = value.strip()
    if not value or value.upper() in {"N/A", "[N/A]", "NOT SUPPORTED", "-"}:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def run_csv(executable: str, arguments: list[str], timeout_s: float) -> list[list[str]]:
    result = subprocess.run(
        [executable, *arguments],
        text=True,
        capture_output=True,
        check=False,
        timeout=timeout_s,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return list(csv.reader(line for line in result.stdout.splitlines() if line.strip()))


def gpu_snapshot(
    executable: str, gpu_index: int, timeout_s: float
) -> tuple[dict[str, Any], dict[int, float]]:
    rows = run_csv(
        executable,
        [
            f"--id={gpu_index}",
            "--query-gpu=index,name,uuid,driver_version,utilization.gpu,"
            "utilization.memory,memory.used,memory.total,power.draw,temperature.gpu",
            "--format=csv,noheader,nounits",
        ],
        timeout_s,
    )
    if not rows or len(rows[0]) < 10:
        raise RuntimeError("nvidia-smi returned an incomplete GPU row")
    row = [item.strip() for item in rows[0]]
    gpu = {
        "index": int(row[0]),
        "name": row[1],
        "uuid": row[2],
        "driver": row[3],
        "compute_util_pct": number(row[4]),
        "memory_controller_util_pct": number(row[5]),
        "memory_used_mib": number(row[6]),
        "memory_total_mib": number(row[7]),
        "power_w": number(row[8]),
        "temperature_c": number(row[9]),
    }
    apps: dict[int, float] = {}
    for app in run_csv(
        executable,
        [
            f"--id={gpu_index}",
            "--query-compute-apps=pid,used_gpu_memory",
            "--format=csv,noheader,nounits",
        ],
        timeout_s,
    ):
        if len(app) >= 2 and app[0].strip().isdigit():
            used = number(app[1])
            if used is not None:
                apps[int(app[0])] = used
    return gpu, apps


def target_snapshot(pid: int, create_time: float) -> dict[str, Any]:
    if not target_is_alive(pid, create_time):
        return {"alive": False, "pids": set(), "cpu_s": 0.0, "rss": 0}
    try:
        root = psutil.Process(pid)
        processes = [root, *root.children(recursive=True)]
    except psutil.Error:
        return {"alive": False, "pids": set(), "cpu_s": 0.0, "rss": 0}

    pids: set[int] = set()
    cpu_s = 0.0
    rss = 0
    for process in processes:
        try:
            cpu_times = process.cpu_times()
            pids.add(process.pid)
            cpu_s += cpu_times.user + cpu_times.system
            rss += process.memory_info().rss
        except psutil.Error:
            continue
    return {"alive": True, "pids": pids, "cpu_s": cpu_s, "rss": rss}


def target_is_alive(pid: int, create_time: float) -> bool:
    try:
        process = psutil.Process(pid)
        return (
            process.is_running()
            and process.status() != psutil.STATUS_ZOMBIE
            and math.isclose(process.create_time(), create_time, abs_tol=1e-3)
        )
    except psutil.Error:
        return False


def percentile(values: list[float], fraction: float) -> float | None:
    ordered = sorted(value for value in values if math.isfinite(value))
    if not ordered:
        return None
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def numeric_values(rows: list[dict[str, Any]], key: str) -> list[float]:
    result: list[float] = []
    for row in rows:
        value = row.get(key)
        if isinstance(value, (int, float)) and math.isfinite(float(value)):
            result.append(float(value))
    return result


def write_json(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def load_metadata(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise SystemExit("--metadata must contain one JSON object")
    return value


def summarize(
    *,
    args: argparse.Namespace,
    rows: list[dict[str, Any]],
    query_error_count: int,
    last_query_error: str | None,
    metadata: dict[str, Any],
    started_at: str,
    target_create_time: float,
    termination_reason: str,
    received_signals: list[int],
    monitor_wall_s: float,
) -> dict[str, Any]:
    alive_rows = [row for row in rows if row.get("target_alive")]
    last_gpu = next(
        (row for row in reversed(alive_rows) if row.get("gpu_name") not in {None, ""}),
        {},
    )
    return {
        "schema_version": 1,
        "scope": "operational-only",
        "observer_mode": "attach-only",
        "label": args.label,
        "started_at": started_at,
        "completed_at": utc_now(),
        "target": {
            "pid": args.pid,
            "create_time": target_create_time,
            "returncode": None,
        },
        "termination": {
            "reason": termination_reason,
            "monitor_received_signals": received_signals,
            "target_was_never_signaled_or_controlled": True,
        },
        "hardware": {
            "gpu_index": last_gpu.get("gpu_index"),
            "gpu": last_gpu.get("gpu_name"),
            "gpu_uuid": last_gpu.get("gpu_uuid"),
            "driver": last_gpu.get("gpu_driver"),
            "gpu_memory_total_mib": max(
                numeric_values(alive_rows, "gpu_memory_total_mib"), default=None
            ),
        },
        "metadata": metadata,
        "timing": {
            "observed_wall_s": rows[-1]["elapsed_s"] if rows else 0.0,
            "monitor_wall_s": monitor_wall_s,
            "compile_s": None,
            "steady_train_s": None,
        },
        "gpu": {
            "compute_util_median_pct": percentile(
                numeric_values(alive_rows, "gpu_compute_util_pct"), 0.5
            ),
            "compute_util_p95_pct": percentile(
                numeric_values(alive_rows, "gpu_compute_util_pct"), 0.95
            ),
            "memory_controller_util_median_pct": percentile(
                numeric_values(alive_rows, "gpu_memory_controller_util_pct"), 0.5
            ),
            "memory_used_peak_mib": max(
                numeric_values(alive_rows, "gpu_memory_used_mib"), default=None
            ),
            "process_memory_peak_mib": max(
                numeric_values(alive_rows, "process_gpu_memory_mib"), default=None
            ),
            "power_median_w": percentile(numeric_values(alive_rows, "power_w"), 0.5),
            "power_p95_w": percentile(numeric_values(alive_rows, "power_w"), 0.95),
            "temperature_peak_c": max(
                numeric_values(alive_rows, "temperature_c"), default=None
            ),
        },
        "host": {
            "process_cpu_median_pct": percentile(
                numeric_values(alive_rows, "process_cpu_pct"), 0.5
            ),
            "process_rss_peak_gib": max(
                numeric_values(alive_rows, "process_rss_gib"), default=None
            ),
            "system_cpu_median_pct": percentile(
                numeric_values(alive_rows, "system_cpu_pct"), 0.5
            ),
        },
        "sampling": {
            "interval_s": args.interval_s,
            "liveness_interval_s": args.liveness_interval_s,
            "sample_count": len(rows),
            "target_alive_sample_count": len(alive_rows),
            "sample_duration_p95_s": percentile(
                numeric_values(rows, "sample_duration_s"), 0.95
            ),
            "monitor_cpu_median_pct": percentile(
                numeric_values(rows, "monitor_cpu_pct"), 0.5
            ),
            "query_error_count": query_error_count,
            "last_query_error": last_query_error,
            "missing_fields": ["phase", "compile_s", "steady_train_s"],
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pid", type=int, required=True, help="PID of an already running trainer")
    parser.add_argument("--label", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--metadata", type=Path)
    parser.add_argument("--interval-s", type=float, default=5.0)
    parser.add_argument("--liveness-interval-s", type=float, default=0.5)
    parser.add_argument("--gpu-index", type=int, default=0)
    parser.add_argument("--nvidia-smi", default="nvidia-smi")
    parser.add_argument("--query-timeout-s", type=float, default=3.0)
    parser.add_argument("--max-samples", type=int)
    args = parser.parse_args()
    if args.pid <= 0:
        parser.error("--pid must be positive")
    if args.interval_s <= 0 or args.liveness_interval_s <= 0 or args.query_timeout_s <= 0:
        parser.error("sampling intervals and timeouts must be positive")
    if args.max_samples is not None and args.max_samples < 1:
        parser.error("--max-samples must be positive")

    try:
        target = psutil.Process(args.pid)
        target_create_time = target.create_time()
        target_name = target.name()
    except psutil.Error as exc:
        raise SystemExit(f"target PID {args.pid} is not available: {exc}") from exc

    metadata = load_metadata(args.metadata)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    raw_path = args.output_dir / "resource_samples.csv"
    log_path = args.output_dir / "monitor.log"
    summary_path = args.output_dir / "efficiency_summary.json"
    started_at = utc_now()
    started_monotonic = time.monotonic()
    stop_event = threading.Event()
    received_signals: list[int] = []
    monitor = psutil.Process()
    monitor.cpu_percent(None)
    rows: list[dict[str, Any]] = []
    query_error_count = 0
    last_query_error: str | None = None
    previous_cpu_s: float | None = None
    previous_cpu_at: float | None = None

    def request_stop(signum: int, _frame: object) -> None:
        received_signals.append(signum)
        stop_event.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    write_json(
        args.output_dir / "monitor_start.json",
        {
            "schema_version": 1,
            "scope": "operational-only",
            "observer_mode": "attach-only",
            "label": args.label,
            "started_at": started_at,
            "target": {
                "pid": args.pid,
                "create_time": target_create_time,
                "name": target_name,
            },
            "interval_s": args.interval_s,
            "liveness_interval_s": args.liveness_interval_s,
            "gpu_index": args.gpu_index,
            "metadata": metadata,
            "non_interference": {
                "launches_target": False,
                "forwards_signals": False,
                "controls_target_exit": False,
            },
        },
    )
    termination_reason = "target_exited"

    with raw_path.open("x", newline="", encoding="utf-8") as handle, log_path.open(
        "x", encoding="utf-8"
    ) as log:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        while True:
            sample_start = time.monotonic()
            elapsed = sample_start - started_monotonic
            process = target_snapshot(args.pid, target_create_time)
            process_cpu = 0.0
            if process["alive"] and previous_cpu_s is not None and previous_cpu_at is not None:
                process_cpu = max(
                    0.0,
                    100.0
                    * (float(process["cpu_s"]) - previous_cpu_s)
                    / max(sample_start - previous_cpu_at, 1e-9),
                )
            if process["alive"]:
                previous_cpu_s = float(process["cpu_s"])
                previous_cpu_at = sample_start

            gpu: dict[str, Any] = {}
            apps: dict[int, float] = {}
            try:
                gpu, apps = gpu_snapshot(
                    args.nvidia_smi, args.gpu_index, args.query_timeout_s
                )
            except Exception as exc:
                message = f"{utc_now()} GPU query failed: {type(exc).__name__}: {exc}"
                query_error_count += 1
                last_query_error = message
                if query_error_count <= 3 or query_error_count % 100 == 0:
                    print(message, file=log, flush=True)

            memory = psutil.virtual_memory()
            pids = process["pids"]
            row: dict[str, Any] = {
                "timestamp_utc": utc_now(),
                "elapsed_s": elapsed,
                "label": args.label,
                "target_pid": args.pid,
                "target_alive": bool(process["alive"]),
                "phase": "unlabeled",
                "gpu_index": gpu.get("index", ""),
                "gpu_name": gpu.get("name", ""),
                "gpu_uuid": gpu.get("uuid", ""),
                "gpu_driver": gpu.get("driver", ""),
                "gpu_compute_util_pct": gpu.get("compute_util_pct", ""),
                "gpu_memory_controller_util_pct": gpu.get(
                    "memory_controller_util_pct", ""
                ),
                "gpu_memory_used_mib": gpu.get("memory_used_mib", ""),
                "gpu_memory_total_mib": gpu.get("memory_total_mib", ""),
                "process_gpu_memory_mib": sum(apps.get(pid, 0.0) for pid in pids),
                "power_w": gpu.get("power_w", ""),
                "temperature_c": gpu.get("temperature_c", ""),
                "process_cpu_pct": process_cpu,
                "process_rss_gib": int(process["rss"]) / (1024**3),
                "system_cpu_pct": psutil.cpu_percent(None),
                "system_ram_used_gib": memory.used / (1024**3),
                "sample_duration_s": 0.0,
                "monitor_cpu_pct": monitor.cpu_percent(None),
            }
            row["sample_duration_s"] = time.monotonic() - sample_start
            rows.append(row)
            writer.writerow(row)
            handle.flush()

            if not process["alive"]:
                termination_reason = "target_exited"
                break
            if args.max_samples is not None and len(rows) >= args.max_samples:
                termination_reason = "max_samples"
                break
            next_sample_at = sample_start + args.interval_s
            should_stop = False
            while True:
                remaining = next_sample_at - time.monotonic()
                if remaining <= 0:
                    break
                if stop_event.wait(min(args.liveness_interval_s, remaining)):
                    termination_reason = "monitor_signal"
                    should_stop = True
                    break
                if not target_is_alive(args.pid, target_create_time):
                    termination_reason = "target_exited"
                    should_stop = True
                    break
            if should_stop:
                break

    summary = summarize(
        args=args,
        rows=rows,
        query_error_count=query_error_count,
        last_query_error=last_query_error,
        metadata=metadata,
        started_at=started_at,
        target_create_time=target_create_time,
        termination_reason=termination_reason,
        received_signals=received_signals,
        monitor_wall_s=time.monotonic() - started_monotonic,
    )
    write_json(summary_path, summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
