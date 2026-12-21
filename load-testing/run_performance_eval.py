#!/usr/bin/env python3
"""
Automated Performance Evaluation Script:
Compares ShopPulse performance across:
  1. Normal Workload (5 concurrent users)
  2. High Workload BEFORE Horizontal Scaling (HPA disabled, fixed 1 replica)
  3. High Workload AFTER Horizontal Scaling (HPA enabled, up to 5 replicas)

Saves JSON & CSV reports in load-testing/results/ for inclusion in the project report.

Usage:
    python3 load-testing/run_performance_eval.py --url http://$(minikube ip):30080
"""
import argparse
import csv
import json
import subprocess
import time
from pathlib import Path

from load_generator import run_stage


def run_cmd(cmd: list[str]) -> str:
    return subprocess.check_output(cmd, text=True).strip()


def get_replica_count(deployment: str = "order-service", namespace: str = "shoppulse") -> int:
    try:
        out = run_cmd(
            [
                "kubectl",
                "get",
                "deployment",
                deployment,
                "-n",
                namespace,
                "-o",
                "jsonpath={.status.readyReplicas}",
            ]
        )
        return int(out) if out else 0
    except Exception:
        return 0


def main():
    parser = argparse.ArgumentParser(description="Before-vs-After HPA Performance Benchmark")
    parser.add_argument("--url", required=True, help="ShopPulse frontend URL (e.g., http://192.168.49.2:30080)")
    parser.add_argument("--high-workers", type=int, default=40, help="Concurrent workers for high workload tests")
    parser.add_argument("--iterations", type=int, default=55000, help="Compute iterations per request")
    args = parser.parse_args()

    results_dir = Path("load-testing/results")
    results_dir.mkdir(parents=True, exist_ok=True)
    results = []

    print("=================================================================")
    print(" PHASE 1: Normal Workload (Baseline — 1 replica, 5 workers)")
    print("=================================================================")
    subprocess.run(["kubectl", "delete", "-f", "k8s/07-hpa.yaml", "--ignore-not-found=true"], check=False)
    subprocess.run(["kubectl", "scale", "deployment/order-service", "-n", "shoppulse", "--replicas=1"], check=True)
    subprocess.run(["kubectl", "rollout", "status", "deployment/order-service", "-n", "shoppulse", "--timeout=90s"], check=True)
    time.sleep(5)

    r1 = run_stage(args.url, workers=5, duration=45, iterations=args.iterations)
    r1["scenario"] = "Normal Workload (Baseline)"
    r1["replicas_end"] = get_replica_count()
    results.append(r1)

    print("\n=================================================================")
    print(" PHASE 2: High Workload BEFORE Scaling (HPA Disabled, 1 replica)")
    print("=================================================================")
    r2 = run_stage(args.url, workers=args.high_workers, duration=60, iterations=args.iterations)
    r2["scenario"] = "High Workload (Before HPA - 1 Replica)"
    r2["replicas_end"] = get_replica_count()
    results.append(r2)

    print("\n=================================================================")
    print(" PHASE 3: High Workload WITH HPA Enabled (1 -> 5 replicas)")
    print("=================================================================")
    subprocess.run(["kubectl", "apply", "-f", "k8s/07-hpa.yaml"], check=True)
    print("[INFO] Running warm-up burst to trigger HPA scale-up...")
    _ = run_stage(args.url, workers=args.high_workers, duration=60, iterations=args.iterations)
    print(f"[INFO] Current ready replicas after HPA scale-up: {get_replica_count()}")

    print("[INFO] Measuring steady-state performance after horizontal scaling...")
    r3 = run_stage(args.url, workers=args.high_workers, duration=60, iterations=args.iterations)
    r3["scenario"] = "High Workload (After HPA Scaled)"
    r3["replicas_end"] = get_replica_count()
    results.append(r3)

    # Save JSON and CSV
    json_path = results_dir / "performance_comparison.json"
    csv_path = results_dir / "performance_comparison.csv"
    json_path.write_text(json.dumps(results, indent=2))

    fieldnames = [
        "scenario",
        "workers",
        "replicas_end",
        "total_requests",
        "throughput_rps",
        "avg_latency_ms",
        "p95_latency_ms",
        "error_rate_pct",
    ]
    with csv_path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in results:
            writer.writerow({k: row[k] for k in fieldnames})

    print("\n================= PERFORMANCE SUMMARY TABLE =================")
    header = f"{'Scenario':<40} | {'Replicas':>8} | {'RPS':>7} | {'Avg(ms)':>8} | {'P95(ms)':>8} | {'Err%':>6}"
    print(header)
    print("-" * len(header))
    for r in results:
        print(
            f"{r['scenario']:<40} | {r['replicas_end']:>8} | {r['throughput_rps']:>7.2f} | "
            f"{r['avg_latency_ms']:>8.1f} | {r['p95_latency_ms']:>8.1f} | {r['error_rate_pct']:>6.2f}"
        )
    print(f"\nSaved results to {json_path} and {csv_path}")


if __name__ == "__main__":
    main()
