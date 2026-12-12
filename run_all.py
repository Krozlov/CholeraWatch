# Run the whole pipeline in order (about 15 minutes): python run_all.py
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = ["01_preprocess.py", "02_build_dataset.py", "tests/test_no_leakage.py",
         "03_model_selection.py", "04_final_model.py", "05_monthly_comparison.py", "06_alarm_threshold.py",
         "07_climate_flood_analysis.py", "08_warning_comparison.py"]
ENV = {**os.environ, "PYTHONWARNINGS": "ignore"}  # hide library warnings so the console shows only results
for s in STEPS:
    print(f"\n----- {s}", flush=True)
    if subprocess.run([sys.executable, str(ROOT / s)], cwd=ROOT, env=ENV).returncode != 0:
        sys.exit(f"Step {s} failed.")
print("\n----- All steps finished. Headline numbers: results/final/final_metrics.json")
