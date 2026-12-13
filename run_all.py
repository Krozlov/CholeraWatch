# Run the whole pipeline in order (about 15 minutes): python run_all.py
# With Ray for the model fits of step 3: python run_all.py --workers 4
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--workers", type=int, default=0, help="Ray workers for step 3 (0 = no Ray, one fit at a time)")
ap.add_argument("--ray-address", default=None, help="join an existing Ray cluster for step 3, e.g. 'auto'")
args = ap.parse_args()

ROOT = Path(__file__).resolve().parent
STEPS = ["01_preprocess.py", "02_build_dataset.py", "tests/test_no_leakage.py",
         "03_model_selection.py", "04_final_model.py", "05_monthly_comparison.py", "06_alarm_threshold.py",
         "07_climate_flood_analysis.py", "08_warning_comparison.py", "09_strain_serotype_analysis.py"]
ENV = {**os.environ, "PYTHONWARNINGS": "ignore"}  # hide library warnings so the console shows only results
mode = f"Ray with {args.workers} workers" if args.workers or args.ray_address else "no Ray"
times = {}
start = time.perf_counter()
for s in STEPS:
    print(f"\n----- {s}", flush=True)
    cmd = [sys.executable, str(ROOT / s)]
    if s == "03_model_selection.py":
        if args.workers:
            cmd += ["--workers", str(args.workers)]
        if args.ray_address:
            cmd += ["--ray-address", args.ray_address]
    t0 = time.perf_counter()
    if subprocess.run(cmd, cwd=ROOT, env=ENV).returncode != 0:
        sys.exit(f"Step {s} failed.")
    times[s] = time.perf_counter() - t0
total = time.perf_counter() - start

print(f"\n----- Time per step ({mode})")
for s, t in times.items():
    print(f"{s:<34}{t:8.1f}s")
print(f"{'Total':<34}{total:8.1f}s")
print("\n----- All steps finished. Headline numbers: results/final/final_metrics.json")
