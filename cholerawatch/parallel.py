# Model selection as independent jobs (fit one model, forecast one year), run one after another or on a Ray cluster.
import os
from functools import lru_cache
from pathlib import Path

import pandas as pd

import config as C
from .backtest import split, calibration_split
from .candidates import CANDIDATES, BASELINES
from .models import ArimaFourier

ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=None)
def _feats(h):
    return pd.read_csv(C.PROCESSED / f"features_h{h}.csv", parse_dates=["origin", "target_date"])


@lru_cache(maxsize=1)
def _base():
    return pd.read_csv(C.PROCESSED / "weekly_base.csv", parse_dates=["week_start"])


def train_valid(h, year):
    # Training rows are all targets before 1 January of the year, validation rows are that year.
    return split(_feats(h), pd.Timestamp(year, 1, 1), pd.Timestamp(year + 1, 1, 1))


def selection_jobs(horizons, years):
    # All model-selection jobs: every candidate for every (horizon, year), plus one ARIMA fit per training end date.
    from .candidates import CANDIDATES as CAND, BASELINES as BASE
    info, ends = {}, {}
    for h in horizons:
        for Y in years:
            tr, va = train_valid(h, Y)
            _, cal_rows, cal_start = calibration_split(tr)
            info[h, Y] = {"va": va, "cal_rows": cal_rows, "end_va": tr["target_date"].max(),
                          "end_cal": cal_start - pd.Timedelta(weeks=h)}
            for end in (info[h, Y]["end_va"], info[h, Y]["end_cal"]):
                ends.setdefault(end, set()).add(h)
    fit_jobs = [("fit", h, Y, name, "va") for h in horizons for Y in years for name in {**BASE, **CAND}]
    arima_jobs = [("arima", str(end.date()), tuple(sorted(hs))) for end, hs in sorted(ends.items())]
    return fit_jobs, arima_jobs, info


def run_job(job):
    # ("fit", h, year, config, "va"|"cal") -> forecasts for the validation year or the calibration rows.
    # ("arima", end_date, horizons) -> ARIMA fitted on data up to end_date, forecasts for every origin per horizon.
    if job[0] == "fit":
        _, h, year, name, part = job
        make = BASELINES.get(name) or CANDIDATES[name]
        tr, va = train_valid(h, year)
        if part == "va":
            return make().fit(tr).predict(va)
        fit_rows, cal_rows, _ = calibration_split(tr)
        return make().fit(fit_rows).predict(cal_rows)
    if job[0] == "arima":
        _, end, horizons = job
        model = ArimaFourier().fit_series(_base(), pd.Timestamp(end))
        return {h: model.forecast_origins(_base(), h) for h in horizons}
    raise ValueError(f"unknown job {job[0]}")


def job_cost(job):
    # Rough relative cost, so the slowest jobs start first and workers finish together.
    if job[0] == "arima":
        return 4
    name = job[3]
    return 3 if "FULL" in name else 2 if name.startswith("GBM") else 1 if name.startswith("GLM") else 0


def start_ray(workers=None, address=None):
    import ray
    if ray.is_initialized():
        return ray
    env = {"env_vars": {"OMP_NUM_THREADS": "1", "PYTHONWARNINGS": "ignore",
                        "PYTHONPATH": str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")}}
    if address:
        ray.init(address=address, runtime_env=env, log_to_driver=False)
    else:
        ray.init(num_cpus=workers, runtime_env=env, include_dashboard=False, log_to_driver=False)
    return ray


def run_jobs(jobs, workers=None, address=None, retries=3):
    # workers=None and no address: run here, one job after another. Otherwise: one Ray task per job.
    order = sorted(range(len(jobs)), key=lambda i: -job_cost(jobs[i]))
    if not workers and not address:
        out = {i: run_job(jobs[i]) for i in order}
        return [out[i] for i in range(len(jobs))]
    ray = start_ray(workers, address)
    task = ray.remote(num_cpus=1, max_retries=retries)(run_job)
    refs = {i: task.remote(jobs[i]) for i in order}
    return ray.get([refs[i] for i in range(len(jobs))])
