# Speed-up and fault tolerance of the distributed model selection (step 3) on Ray.
# python scripts/ray_benchmark.py                  all horizons, workers 1, 2, 4, 8, 16 (capped at the CPU count)
# python scripts/ray_benchmark.py --quick          1 week ahead only, for a fast check
# python scripts/ray_benchmark.py --workers 1,4,8  choose the worker counts
# python scripts/ray_benchmark.py --address auto   use a running multi-machine Ray cluster
import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYTHONWARNINGS", "ignore")

import config as C  # noqa: E402
from cholerawatch.candidates import BASELINES  # noqa: E402
from cholerawatch.metrics import point_metrics  # noqa: E402
from cholerawatch.parallel import run_jobs, selection_jobs, start_ray  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--workers", default=None, help="comma-separated worker counts, default 1,2,4,8,16 up to the CPU count")
ap.add_argument("--quick", action="store_true", help="1 week ahead only")
ap.add_argument("--kill", type=int, default=2, help="worker processes to kill in the fault-tolerance run")
ap.add_argument("--address", default=None, help="Ray cluster address for a multi-machine run")
args = ap.parse_args()

OUT = C.RESULTS / "distributed"
OUT.mkdir(parents=True, exist_ok=True)
cpus = os.cpu_count() or 1
counts = [int(w) for w in args.workers.split(",")] if args.workers else [w for w in (1, 2, 4, 8, 16) if w <= cpus]
horizons = [1] if args.quick else C.HORIZONS
fit_jobs, arima_jobs, info = selection_jobs(horizons, C.VALID_YEARS)
jobs = fit_jobs + arima_jobs
print(f"{len(jobs)} independent model fits ({len(fit_jobs)} candidate fits, {len(arima_jobs)} ARIMA fits), "
      f"horizons {horizons}, {cpus} CPUs on this machine")


def chosen_models(results):
    # Repeat the step-3 choice (lowest Poisson deviance) from a set of job results.
    out = dict(zip(jobs, results))
    pick = {}
    for h in horizons:
        y = np.concatenate([info[h, Y]["va"]["y"].to_numpy() for Y in C.VALID_YEARS])
        names = sorted({j[3] for j in fit_jobs if j[1] == h})
        mu = {n: np.concatenate([out["fit", h, Y, n, "va"] for Y in C.VALID_YEARS]) for n in names}
        arima = {pd.Timestamp(j[1]): out[j] for j in arima_jobs}
        mu["ARIMA"] = np.concatenate([arima[info[h, Y]["end_va"]][h].reindex(info[h, Y]["va"]["origin"]).to_numpy()
                                      for Y in C.VALID_YEARS])
        dev = {n: point_metrics(y, np.clip(m, .05, None))["PoissonDev"] for n, m in mu.items()}
        glm = min((n for n in dev if n.startswith("GLM")), key=dev.get)
        gbm = min((n for n in dev if n.startswith("GBM")), key=dev.get)
        dev["ENSEMBLE"] = point_metrics(y, np.clip((mu[glm] + mu[gbm] + mu["ARIMA"]) / 3, .05, None))["PoissonDev"]
        pick[h] = min((n for n in dev if n not in BASELINES), key=dev.get)
    return pick


def max_difference(a, b):
    # Largest absolute difference between two sets of job results.
    worst = 0.0
    for x, y in zip(a, b):
        if isinstance(x, dict):
            worst = max(worst, max(float(np.nanmax(np.abs(x[k].to_numpy() - y[k].to_numpy()))) for k in x))
        else:
            worst = max(worst, float(np.max(np.abs(np.asarray(x) - np.asarray(y)))))
    return worst


def timed(workers=None, address=None):
    t = time.perf_counter()
    res = run_jobs(jobs, workers=workers, address=address)
    return res, time.perf_counter() - t


# ----- reference: the normal step-3 way, one process, one job after another
print("\n----- reference run, one process")
from threadpoolctl import threadpool_limits  # noqa: E402
with threadpool_limits(1):   # one thread, like one Ray worker
    ref, t_ref = timed()
ref_pick = chosen_models(ref)
print(f"time {t_ref:.0f}s, chosen: {ref_pick}")

# ----- speed-up: the same jobs on 1, 2, 4, ... Ray workers
import ray  # noqa: E402

rows = []
for w in counts if not args.address else [None]:
    ray.shutdown()
    start_ray(w, args.address)
    n_workers = w or int(ray.cluster_resources().get("CPU", 0))
    res, t = timed(w, args.address)
    pick = chosen_models(res)
    rows.append({"workers": n_workers, "seconds": round(t, 1), "max_forecast_difference": max_difference(ref, res),
                 "same_chosen_models": pick == ref_pick})
    print(f"\n----- {n_workers} workers: {t:.0f}s, chosen models identical: {pick == ref_pick}, "
          f"largest forecast difference {rows[-1]['max_forecast_difference']:.1e}")
ray.shutdown()
sp = pd.DataFrame(rows)
base_t = sp.loc[sp.workers == sp.workers.min(), "seconds"].iat[0] * sp.workers.min()
sp["speedup"] = (base_t / sp["seconds"]).round(2)
sp["efficiency"] = (sp["speedup"] / sp["workers"]).round(2)
sp.to_csv(OUT / "ray_speedup.csv", index=False)

# ----- fault tolerance: kill worker processes in the middle of a run, Ray re-runs their lost jobs
w_ft = max(counts) if not args.address else None
start_ray(w_ft, args.address)
killed = []


def killer():
    import psutil
    time.sleep(max(2.0, 0.3 * float(sp["seconds"].min())))
    victims = [p for p in psutil.process_iter(["pid", "cmdline"])
               if any("ray::run_job" in c for c in (p.info["cmdline"] or []))][:args.kill]
    for p in victims:
        try:
            p.kill()
            killed.append(p.info["pid"])
        except psutil.Error:
            pass


th = threading.Thread(target=killer, daemon=True)
th.start()
res_ft, t_ft = timed(w_ft, args.address)
th.join()
ray.shutdown()
ft = {"workers": w_ft or "cluster", "workers_killed": len(killed), "killed_pids": killed,
      "jobs": len(jobs), "jobs_completed": len(res_ft), "seconds": round(t_ft, 1),
      "seconds_without_failure": float(sp["seconds"].iloc[-1]),
      "max_forecast_difference": max_difference(ref, res_ft), "same_chosen_models": chosen_models(res_ft) == ref_pick}
json.dump(ft, open(OUT / "ray_fault_tolerance.json", "w"), indent=2)
json.dump({"cpus": cpus, "horizons": horizons, "jobs": len(jobs), "reference_seconds": round(t_ref, 1),
           "chosen": {f"h{h}": c for h, c in ref_pick.items()}}, open(OUT / "ray_setup.json", "w"), indent=2)

# ----- figure: measured speed-up against perfect speed-up
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
fig, ax = plt.subplots(figsize=(5.5, 3.6))
ax.plot(sp.workers, sp.workers, color="#999999", ls="--", lw=1, label="Perfect speed-up")
ax.plot(sp.workers, sp.speedup, color="#257de0", marker="o", lw=2, label="Measured")
for x, y in zip(sp.workers, sp.speedup):
    ax.annotate(f"{y:.1f}x", (x, y), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8)
ax.set_xlabel("Ray workers")
ax.set_ylabel("Speed-up")
ax.set_xticks(sp.workers)
ax.spines[["top", "right"]].set_visible(False)
ax.grid(axis="y", color="#e5e5e5", lw=.7)
ax.legend(frameon=False)
fig.tight_layout()
fig.savefig(C.RESULTS / "figures" / "ray_speedup.png", dpi=150)

print("\n----- speed-up")
print(sp.to_string(index=False))
print(f"\n----- fault tolerance: killed {len(killed)} worker process(es) during a {ft['workers']}-worker run; "
      f"{ft['jobs_completed']}/{ft['jobs']} jobs completed in {t_ft:.0f}s "
      f"(no failure: {ft['seconds_without_failure']:.0f}s); chosen models identical: {ft['same_chosen_models']}")
print(f"Saved to {OUT} (ray_*) and results/figures/ray_speedup.png")
