"""
Load, scaling and failover test for the Docker deployment (distributed-systems evaluation).

Sends requests through the nginx load balancer for a fixed time and reports throughput,
latency, errors and which replica answered each request (the X-Served-By header).
The load comes from several client processes so that the client is not the bottleneck
(one Python process tops out near 600 requests/s).

With --crash, the API process inside one replica is stopped part-way through, as if it had
crashed. The script records when the container went down, when Docker's restart policy
brought it back and when its health check passed again, and how many requests failed.

    python scripts/serving_benchmark.py --label 3-replicas
    python scripts/serving_benchmark.py --label crash --crash cholerawatch-api-2 --crash-after 5 --duration 40
    docker compose up -d --scale api=1 --no-recreate && docker compose restart lb
    python scripts/serving_benchmark.py --label 1-replica

The default endpoint is /api/weekly/history (the 143 kB payload the dashboard loads), so each
request is real work for the API. Results go to results/distributed_serving/:
benchmark_runs.csv (one row per run), requests_<run>.csv (every request) and per_second_<run>.csv.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import subprocess
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "results" / "distributed_serving"

# Stops uvicorn (PID 1 in the container) from inside. A signal from `docker kill` would count
# as a manual stop and Docker would NOT restart the container; an exit from inside does.
CRASH_CMD = ["python", "-c", "import os, signal; os.kill(1, signal.SIGTERM)"]


# ---------------------------------------------------------------- load (one client process)

async def _client(url: str, connections: int, start_at: float, end_at: float, timeout: float) -> list:
    import httpx

    log: list = []
    limits = httpx.Limits(max_connections=connections, max_keepalive_connections=connections)
    async with httpx.AsyncClient(timeout=timeout, limits=limits) as client:
        await asyncio.sleep(max(0.0, start_at - time.time()))

        async def worker():
            while time.time() < end_at:
                t = time.time()
                try:
                    r = await client.get(url)
                    await r.aread()
                    status, served = r.status_code, r.headers.get("x-served-by", "?")
                except httpx.HTTPError as e:
                    status, served = 0, type(e).__name__
                log.append((round(t - start_at, 4), round((time.time() - t) * 1000, 2), status, served))

        await asyncio.gather(*(worker() for _ in range(connections)))
    return log


def client_process(url: str, connections: int, start_at: float, end_at: float, timeout: float) -> list:
    return asyncio.run(_client(url, connections, start_at, end_at, timeout))


# ---------------------------------------------------------------- crash and recovery

def _inspect(container: str) -> tuple[int, str, str]:
    fmt = "{{.RestartCount}} {{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}"
    out = subprocess.run(["docker", "inspect", "-f", fmt, container], capture_output=True, text=True)
    parts = out.stdout.split()
    if len(parts) != 3:
        return -1, "missing", "none"
    return int(parts[0]), parts[1], parts[2]


def crash_and_watch(container: str, after: float, start_at: float, events: list, give_up: float = 120):
    time.sleep(max(0.0, start_at + after - time.time()))
    restarts0, _, _ = _inspect(container)
    t = lambda: round(time.time() - start_at, 2)
    proc = subprocess.run(["docker", "exec", container, *CRASH_CMD], capture_output=True, text=True)
    events.append({"t": t(), "event": f"stopped the API process inside {container}",
                   "ok": proc.returncode == 0, "detail": (proc.stderr or proc.stdout).strip()[:200]})
    seen_down = seen_back = seen_starting = False
    back_at = 0.0
    deadline = time.time() + give_up
    while time.time() < deadline:
        restarts, status, health = _inspect(container)
        if not seen_down and (status != "running" or restarts > restarts0):
            events.append({"t": t(), "event": f"container {status} (restart count {restarts})"})
            seen_down = True
        if seen_down and not seen_back and status == "running" and restarts > restarts0:
            events.append({"t": t(), "event": "restarted by Docker's restart policy"})
            seen_back, back_at = True, time.time()
        if seen_back and health == "starting":
            seen_starting = True
        if seen_back and health in ("healthy", "none") and (seen_starting or time.time() - back_at > 2):
            events.append({"t": t(), "event": "health check passed again"})
            return
        time.sleep(0.25)
    events.append({"t": t(), "event": f"not healthy again within {give_up:.0f} s"})


# ---------------------------------------------------------------- run and report

def run(a) -> tuple[dict, list]:
    url = a.url.rstrip("/") + a.path
    start_at = time.time() + 2.0          # give the client processes time to start
    end_at = start_at + a.duration
    per_client = max(1, a.concurrency // a.clients)
    events: list = []
    watcher = None
    if a.crash:
        watcher = threading.Thread(target=crash_and_watch, args=(a.crash, a.crash_after, start_at, events))
        watcher.start()
    with ProcessPoolExecutor(a.clients) as pool:
        futs = [pool.submit(client_process, url, per_client, start_at, end_at, a.timeout) for _ in range(a.clients)]
        log = [row for f in futs for row in f.result()]
    if watcher:
        watcher.join()
    log.sort()
    ok = [r for r in log if 200 <= r[2] < 300]
    lat = sorted(r[1] for r in ok)
    pct = lambda q: lat[min(len(lat) - 1, int(q * len(lat)))] if lat else None
    wall = max((r[0] + r[1] / 1000 for r in log), default=a.duration)
    res = {
        "label": a.label, "time_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "url": url, "duration_s": a.duration, "clients": a.clients, "concurrency": per_client * a.clients,
        "requests": len(log), "ok": len(ok), "errors": len(log) - len(ok),
        "error_rate_pct": round(100 * (len(log) - len(ok)) / max(1, len(log)), 3),
        "throughput_rps": round(len(ok) / wall, 1),
        "p50_ms": pct(0.50), "p95_ms": pct(0.95), "p99_ms": pct(0.99),
        "replicas_seen": len({r[3] for r in ok}),
        "share_by_replica": dict(Counter(r[3] for r in ok).most_common()),
        "events": events,
    }
    return res, log


def save(res: dict, log: list) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    stem = f"{res['time_utc'].replace(':', '')}_{res['label']}"
    with open(OUT / f"requests_{stem}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t", "latency_ms", "status", "served_by"])
        w.writerows(log)
    # Requests per second answered by each replica, and errors per second (for the timeline figure).
    replicas = sorted(res["share_by_replica"])
    bins: dict = defaultdict(Counter)
    for t, _, status, served in log:
        bins[int(t)]["errors" if not 200 <= status < 300 else served] += 1
    with open(OUT / f"per_second_{stem}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["second", *replicas, "errors"])
        for s in sorted(bins):
            w.writerow([s, *(bins[s][r] for r in replicas), bins[s]["errors"]])
    runs = OUT / "benchmark_runs.csv"
    row = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in res.items()}
    new = not runs.exists()
    with open(runs, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


def main():
    ap = argparse.ArgumentParser(description="Load, scaling and failover test through the load balancer.")
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--path", default="/api/weekly/history")
    ap.add_argument("--duration", type=float, default=20, help="seconds of load")
    ap.add_argument("--clients", type=int, default=4, help="client processes generating load")
    ap.add_argument("--concurrency", type=int, default=64, help="open connections in total")
    ap.add_argument("--timeout", type=float, default=30)
    ap.add_argument("--label", default="run")
    ap.add_argument("--crash", help="container whose API process is stopped during the run, e.g. cholerawatch-api-2")
    ap.add_argument("--crash-after", type=float, default=5.0, help="seconds into the run")
    a = ap.parse_args()

    res, log = run(a)
    print(json.dumps(res, indent=2))
    if res["ok"] == 0:
        raise SystemExit(f"No request succeeded; is the deployment running at {a.url}? Nothing was saved.")
    save(res, log)


if __name__ == "__main__":
    main()
