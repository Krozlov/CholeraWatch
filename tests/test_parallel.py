# Model selection jobs give the same forecasts one by one and on Ray workers.
import importlib.util

import numpy as np
import pytest

import config as C

pytestmark = pytest.mark.skipif(not (C.PROCESSED / "features_h1.csv").exists(), reason="run 01 and 02 first")


def test_job_list_covers_every_candidate():
    from cholerawatch.candidates import BASELINES, CANDIDATES
    from cholerawatch.parallel import selection_jobs
    fit_jobs, arima_jobs, info = selection_jobs([1], [2017, 2018])
    assert len(fit_jobs) == 2 * (len(BASELINES) + len(CANDIDATES))
    assert len(info) == 2 and arima_jobs


@pytest.mark.skipif(importlib.util.find_spec("ray") is None, reason="ray not installed")
def test_ray_matches_one_process():
    from threadpoolctl import threadpool_limits
    from cholerawatch.parallel import run_jobs
    jobs = [("fit", 1, 2018, "GLM(alpha=0.01)", "va"), ("fit", 1, 2018, "GBM-AR#0", "va"),
            ("fit", 1, 2017, "Persistence", "va"), ("fit", 2, 2018, "GBM-FULL#3", "cal")]
    with threadpool_limits(1):
        here = run_jobs(jobs)
    import ray
    try:
        there = run_jobs(jobs, workers=2)
    finally:
        ray.shutdown()
    for a, b in zip(here, there):
        assert np.array_equal(a, b)
