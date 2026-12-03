"""Reproducible fixture-only HTTP workload; never runs paid inference."""

import concurrent.futures
import json
import os
import platform
import statistics
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

BASE = os.getenv("P01_BASE_URL", "http://127.0.0.1:5181").rstrip("/")


def api(path, body=None, idempotency_key=None):
    headers = {"X-API-Key": os.environ["P01_API_KEY"], "Content-Type": "application/json"}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    request = urllib.request.Request(
        f"{BASE}{path}", data=json.dumps(body).encode() if body else None, headers=headers,
    )
    with urllib.request.urlopen(request, timeout=130) as response:
        return json.load(response)


def main():
    session = api("/api/v1/session")
    if session["provider"] != "fixture":
        raise RuntimeError("This benchmark requires explicit fixture mode; live spend is not allowed")
    scenarios = [(mode, target) for mode in ("workflow", "agent") for target in (9, 17, 23, 31)] * 4

    def run(scenario):
        mode, target = scenario
        start = time.perf_counter()
        task = api("/api/v1/tasks", {
            "tenant_id": session["tenant_id"], "caller_id": session["caller_id"],
            "purpose": "Version 1 reproducible fixture benchmark", "mode": mode,
            "start": 1, "target": target, "max_steps": 64, "timeout_seconds": 20,
        }, str(uuid4()))
        while task["snapshot"]["status"] in {"queued", "running"}:
            time.sleep(0.02)
            task = api(f"/api/v1/tasks/{task['id']}")
        return {
            "mode": mode, "target": target, "seconds": time.perf_counter() - start,
            "status": task["snapshot"]["status"], "steps": task["snapshot"]["steps"],
        }

    started = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(run, scenarios))
    elapsed = time.perf_counter() - started
    samples = sorted(result["seconds"] for result in results)
    quantiles = statistics.quantiles(samples, n=100, method="inclusive")
    report = {
        "version": 1, "timestamp": datetime.now(UTC).isoformat(),
        "environment": platform.platform(), "provider": "fixture",
        "workload": {"concurrency": 4, "requests": len(scenarios), "poll_interval_seconds": 0.02,
                     "targets": [9, 17, 23, 31], "repeats_per_mode_target": 4},
        "measurement": "Client HTTP submission-to-terminal latency, including polling overhead",
        "p50_seconds": statistics.median(samples), "p95_seconds": quantiles[94],
        "p99_seconds": quantiles[98], "throughput_per_second": len(samples) / elapsed,
        "completed": sum(result["status"] == "completed" for result in results),
        "results": results,
    }
    output = Path(__file__).with_name("results.json")
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: value for key, value in report.items() if key != "results"}, indent=2))
    if report["completed"] != len(scenarios):
        raise RuntimeError("Benchmark contains non-completed tasks; inspect eval/results.json")


if __name__ == "__main__":
    main()
