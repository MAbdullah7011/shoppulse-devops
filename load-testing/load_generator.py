#!/usr/bin/env python3
"""
Progressive Workload Generator for ShopPulse HPA Demonstration.
Uses only Python standard library so it runs anywhere with zero extra packages.

Example:
    python3 load-testing/load_generator.py --url http://192.168.49.2:30080 --duration 120 --workers 35
"""
import argparse
import concurrent.futures
import statistics
import subprocess
import time
import urllib.error
import urllib.request


def hit_endpoint(url: str, timeout: float = 12.0):
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            resp.read()
            return resp.status, (time.perf_counter() - start) * 1000.0
    except Exception:
        return 0, (time.perf_counter() - start) * 1000.0


def get_hpa_snapshot(namespace: str = "shoppulse") -> str:
    try:
        out = subprocess.check_output(
            ["kubectl", "get", "hpa", "order-service-hpa", "-n", namespace, "--no-headers"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out
    except Exception:
        return "(kubectl unavailable)"


def run_stage(base_url: str, workers: int, duration: int, iterations: int):
    target_url = f"{base_url.rstrip('/')}/api/compute?iterations={iterations}"
    end_time = time.time() + duration
    latencies = []
    success = 0
    errors = 0

    def worker_loop():
        nonlocal success, errors
        local_lat = []
        local_ok = 0
        local_err = 0
        while time.time() < end_time:
            code, ms = hit_endpoint(target_url)
            if code == 200:
                local_ok += 1
                local_lat.append(ms)
            else:
                local_err += 1
        return local_ok, local_err, local_lat

    print(f"\n[LOAD] Running {workers} concurrent workers for {duration}s -> {target_url}")
    start_ts = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(worker_loop) for _ in range(workers)]
        while time.time() < end_time:
            time.sleep(10)
            elapsed = int(time.time() - start_ts)
            print(f"  t={elapsed:3d}s | HPA: {get_hpa_snapshot()}")

        for f in futures:
            ok, err, lats = f.result()
            success += ok
            errors += err
            latencies.extend(lats)

    total_time = max(time.time() - start_ts, 0.001)
    rps = (success + errors) / total_time
    avg_ms = statistics.mean(latencies) if latencies else 0.0
    p95_ms = (
        statistics.quantiles(latencies, n=20)[18]
        if len(latencies) >= 20
        else (max(latencies) if latencies else 0.0)
    )
    err_pct = (errors / max(success + errors, 1)) * 100.0
    print(
        f"[RESULT] Workers={workers} | Total={success+errors} | OK={success} | Err={errors} ({err_pct:.2f}%) | "
        f"RPS={rps:.2f} | Avg={avg_ms:.1f}ms | P95={p95_ms:.1f}ms"
    )
    return {
        "workers": workers,
        "duration_s": round(total_time, 1),
        "total_requests": success + errors,
        "success": success,
        "errors": errors,
        "error_rate_pct": round(err_pct, 2),
        "throughput_rps": round(rps, 2),
        "avg_latency_ms": round(avg_ms, 2),
        "p95_latency_ms": round(p95_ms, 2),
    }


def main():
    parser = argparse.ArgumentParser(description="Progressive HTTP load generator for ShopPulse HPA demo")
    parser.add_argument("--url", required=True, help="Base URL of ShopPulse frontend (e.g., http://192.168.49.2:30080)")
    parser.add_argument("--workers", type=int, default=35, help="Peak concurrent workers")
    parser.add_argument("--duration", type=int, default=90, help="Duration of peak load stage in seconds")
    parser.add_argument("--iterations", type=int, default=55000, help="PBKDF2 work iterations per request")
    parser.add_argument("--progressive", action="store_true", help="Ramp through low -> medium -> high stages")
    args = parser.parse_args()

    if args.progressive:
        run_stage(args.url, workers=5, duration=30, iterations=args.iterations)
        run_stage(args.url, workers=20, duration=45, iterations=args.iterations)
        run_stage(args.url, workers=args.workers, duration=args.duration, iterations=args.iterations)
    else:
        run_stage(args.url, workers=args.workers, duration=args.duration, iterations=args.iterations)


if __name__ == "__main__":
    main()
