# Serving layer for the API and chatbot: reads data/raw and results, never refits models.
from __future__ import annotations

import json
from functools import lru_cache

import numpy as np
import pandas as pd

import config as C

DATA_SOURCE = "icddrb_ddss_weekly_monir2026"
FINAL = C.RESULTS / "final"
LIVE_FORECAST = FINAL / "live_forecast.json"
TEST_PREDICTIONS = FINAL / "test_predictions_2019_2024.csv"
FINAL_METRICS = FINAL / "final_metrics.json"
ALARM_RULE = C.RESULTS / "alarm_threshold" / "alarm_rule.json"
ALARM_TABLE = C.RESULTS / "alarm_threshold" / "alarm_rules_validation_and_test.csv"
BENCHMARK = C.RESULTS / "selection" / "metrics_overall.csv"
SIGNIFICANCE = C.RESULTS / "selection" / "significance.csv"
CLIMATE_VALUE = C.RESULTS / "selection" / "climate_value.csv"
WARNING_METHODS = C.RESULTS / "warning_comparison" / "warning_methods_2019_2024.csv"
ALARM_LOG = C.RESULTS / "warning_comparison" / "weekly_alarm_log_2019_2024.csv"
ASSOCIATIONS = C.RESULTS / "climate_flood" / "associations_weekly.csv"
ONSET_RESULTS = C.RESULTS / "climate_flood" / "onset_warning_results.csv"
COMBINED_METHOD = "4. Combined: onset (5%) + main model"
MODEL_NAMES = {"ENSEMBLE": "Ensemble (Poisson GLM + gradient boosting + ARIMA)",
               "ARIMA": "ARIMA(1,1,1) with yearly Fourier terms", "GLM": "Poisson GLM", "GBM": "Gradient boosting"}


class WeeklyDataMissing(RuntimeError):
    pass


def _need(*paths):
    missing = [str(p.relative_to(C.ROOT)) for p in paths if not p.exists()]
    if missing:
        raise WeeklyDataMissing("missing " + ", ".join(missing) + " (run python run_all.py)")


def _key(*paths) -> tuple:
    _need(*paths)
    return tuple((str(p), p.stat().st_mtime) for p in paths)


@lru_cache(maxsize=2)
def _weekly(key: tuple) -> pd.DataFrame:
    df = pd.read_csv(C.RAW_WEEKLY, index_col=0, parse_dates=["week"])
    return df.rename(columns={"week": "week_start", "Cholera_case": "cases"}).sort_values("week_start").reset_index(drop=True)


def weekly_series() -> pd.DataFrame:
    return _weekly(_key(C.RAW_WEEKLY))


def monthly_series() -> pd.Series:
    # Monthly totals for the outlook: each week's cases are spread evenly over its 7 days, so weeks crossing a month end are split.
    w = weekly_series()
    days = pd.DataFrame({"day": w["week_start"].repeat(7).to_numpy() + np.tile(np.arange(7), len(w)) * pd.Timedelta(days=1),
                         "cases": np.repeat(w["cases"].to_numpy(float) / 7.0, 7)})
    s = days.groupby(days["day"].dt.to_period("M"))["cases"].sum()
    s.index = s.index.to_timestamp()
    return s.iloc[1:-1].asfreq("MS")  # first and last months are partial


def _r(v, n=2):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else round(float(v), n)


def history() -> dict:
    _need(C.RAW_WEEKLY, TEST_PREDICTIONS, FINAL_METRICS, ALARM_RULE)
    w = weekly_series()
    weeks = [{"week": d.strftime("%Y-%m-%d"), "cases": int(c), "rain_mm": _r(r, 1), "temp_c": _r(t, 1)}
             for d, c, r, t in zip(w["week_start"], w["cases"], w["Rainfall"], w["AvgT"])]
    tp = pd.read_csv(TEST_PREDICTIONS)
    tp = tp[tp["h"] == 1].sort_values("target_date")
    line = json.loads(ALARM_RULE.read_text())["h1"]["alarm_if_probability_at_least"]
    combined = {}
    if ALARM_LOG.exists():
        log = pd.read_csv(ALARM_LOG)
        if COMBINED_METHOD in log:
            combined = dict(zip(log["target_date"], log[COMBINED_METHOD].astype(bool)))
    bt_weeks = [{"week": r.target_date, "observed": int(r.observed), "forecast": _r(r.forecast),
                 "lo80": _r(r.lo80, 0), "hi80": _r(r.hi80, 0), "outbreak_line": _r(r.threshold, 0),
                 "p_above_normal": _r(r.p_above_normal, 3), "above_normal": bool(r.above_normal),
                 "alarm": bool(r.p_above_normal >= line), "recommended_alarm": combined.get(r.target_date)}
                for r in tp.itertuples()]
    m = json.loads(FINAL_METRICS.read_text())["h1"]
    t, ob = m["test_2019_2024"], m["test_outbreak"]
    return {
        "data_source": DATA_SOURCE,
        "first_week": weeks[0]["week"], "last_week": weeks[-1]["week"], "n_weeks": len(weeks),
        "weeks": weeks,
        "backtest": {
            "description": ("One-week-ahead forecasts from a model tuned and fitted on data up to 2018 only, "
                            "then frozen and scored on every week of 2019-2024."),
            "horizon_weeks": 1, "start": bt_weeks[0]["week"], "end": bt_weeks[-1]["week"], "n_weeks": len(bt_weeks),
            "model": MODEL_NAMES.get(m["chosen_model"], m["chosen_model"]),
            "mae": _r(t["MAE"]), "r2": _r(t["R2"], 3), "coverage80": _r(t["Cov80"], 3),
            "mae_persistence": _r(m["test_baselines"]["Persistence"]["MAE"]),
            "mae_seasonal_naive": _r(m["test_baselines"]["Seasonal naive"]["MAE"]),
            "outbreak_auc": _r(ob["ROC_AUC"], 3), "alarm_line": line,
            "weeks": bt_weeks,
        },
    }


def forecast() -> dict:
    _need(LIVE_FORECAST)
    live = json.loads(LIVE_FORECAST.read_text())
    rows = sorted(live["forecasts"], key=lambda f: f["horizon_weeks"])
    h1 = rows[0]
    horizons = [{"horizon_weeks": f["horizon_weeks"], "week": f["target_week"],
                 "model": MODEL_NAMES.get(f["model"], f["model"]),
                 "expected_cases": f["expected_cases"], "interval80": f["interval80"], "interval90": f["interval90"],
                 "outbreak_line": f["above_normal_threshold"], "p_above_normal": f["p_above_normal"],
                 "alarm_line": f.get("alarm_line"), "alarm": f.get("alarm")} for f in rows]
    rec = None
    if "recommended_alarm" in h1:
        rec = {"week": h1["target_week"], "on": h1["recommended_alarm"], "rule": h1["recommended_alarm_rule"],
               "current_week_cases": h1["current_week_cases"], "current_week_above_line": h1["current_week_above_line"],
               "onset_probability": h1["onset_probability"], "onset_alarm_line": h1["onset_alarm_line"]}
    return {
        "data_source": DATA_SOURCE,
        "last_observed_week": h1["origin_week"],
        "generated": live.get("generated"),
        "horizons": horizons,
        "recommended_alarm": rec,
        "caveats": [
            f"Case data end with the week starting {h1['origin_week']}, so these forecasts are for the weeks after it, not for today.",
            "Counts are culture-confirmed cholera at icddr,b Dhaka Hospital from a 2% systematic patient sample, not population totals.",
            "Forecasts are most useful 1-2 weeks ahead; at 4-8 weeks they are close to the usual seasonal level.",
            "Rainfall and temperature are linked to cholera, but weather, river flow and El Nino did not improve these forecasts, so they are not used.",
        ],
        "note": live.get("note"),
    }


def _csv(path) -> pd.DataFrame | None:
    return pd.read_csv(path) if path.exists() else None


def findings() -> dict:
    out: dict = {"sources": {}}
    bm, sig = _csv(BENCHMARK), _csv(SIGNIFICANCE)
    if bm is not None:
        dm = {}
        if sig is not None:
            s = sig[sig["vs"] == "Persistence"]
            dm = {(r.model, int(r.h)): float(r.DM_p) for r in s.itertuples()}
        out["benchmark"] = [{"model": r.model, "horizon_weeks": int(r.h), "mae": _r(r.MAE), "r2": _r(r.R2, 3),
                             "coverage80": _r(r.Cov80, 3), "outbreak_auc": _r(r.outbreak_ROC_AUC, 3),
                             "p_vs_persistence": _r(dm.get((r.model, int(r.h))), 4)} for r in bm.itertuples()]
        out["sources"]["benchmark"] = str(BENCHMARK.relative_to(C.ROOT))
    if FINAL_METRICS.exists():
        fm = json.loads(FINAL_METRICS.read_text())
        out["final_test"] = [{"horizon_weeks": int(k[1:]), "model": MODEL_NAMES.get(v["chosen_model"], v["chosen_model"]),
                              "mae_train": _r(v["train_insample"]["MAE"]), "mae_test": _r(v["test_2019_2024"]["MAE"]),
                              "r2_test": _r(v["test_2019_2024"]["R2"], 3), "coverage80": _r(v["test_2019_2024"]["Cov80"], 3),
                              "coverage90": _r(v["test_2019_2024"]["Cov90"], 3), "outbreak_auc": _r(v["test_outbreak"]["ROC_AUC"], 3)}
                             for k, v in fm.items()]
        out["sources"]["final_test"] = str(FINAL_METRICS.relative_to(C.ROOT))
    cv = _csv(CLIMATE_VALUE)
    if cv is not None:
        out["forecast_climate"] = [{"horizon_weeks": int(r.h), "added": r.added, "mae_cases_only": _r(r.MAE_AR_only),
                                    "mae_with": _r(r.MAE_with), "change_pct": _r(r._5, 1), "p_value": _r(r.DM_p, 4)}
                                   for r in cv.itertuples()]
        out["sources"]["forecast_climate"] = str(CLIMATE_VALUE.relative_to(C.ROOT))
    at = _csv(ALARM_TABLE)
    if at is not None:
        p = at[at["rule"].str.startswith("PRIMARY")]
        out["alarm"] = [{"horizon_weeks": int(r.h), "alarm_line": _r(r.alarm_line, 2), "caught": int(r.test_caught),
                         "outbreak_weeks": int(r.test_events), "missed": int(r.test_missed), "false_alarms": int(r.test_false_alarms),
                         "false_alarms_per_year": _r(r.test_false_alarms_per_year, 1), "precision": _r(r.test_precision, 3)}
                        for r in p.itertuples()]
        out["sources"]["alarm"] = str(ALARM_TABLE.relative_to(C.ROOT))
    wm = _csv(WARNING_METHODS)
    if wm is not None:
        out["warning_methods"] = [{"method": r.method, "tp": int(r.TP), "fn": int(r.FN), "fp": int(r.FP), "tn": int(r.TN),
                                   "sensitivity": _r(r.sensitivity, 3), "specificity": _r(r.specificity, 3),
                                   "precision": _r(r.precision, 3), "false_alarm_weeks_per_year": _r(r.false_alarm_weeks_per_year, 1),
                                   "outbreak_starts_warned": int(r.first_weeks_caught), "outbreaks": int(r.outbreaks),
                                   "continuing_weeks_caught": int(r.continuing_weeks_caught), "continuing_weeks": int(r.continuing_weeks)}
                                  for r in wm.itertuples()]
        out["sources"]["warning_methods"] = str(WARNING_METHODS.relative_to(C.ROOT))
    asc = _csv(ASSOCIATIONS)
    if asc is not None:
        out["associations"] = [{"exposure": r.exposure, "lag_weeks": int(r.lag_weeks), "unit": r.unit,
                                "rate_ratio": _r(r.rate_ratio, 3), "ci_low": _r(r.ci_low, 3), "ci_high": _r(r.ci_high, 3),
                                "p_value": _r(r.p, 4), "p_corrected": _r(r.p_BH, 4)} for r in asc.itertuples()]
        out["sources"]["associations"] = str(ASSOCIATIONS.relative_to(C.ROOT))
    on = _csv(ONSET_RESULTS)
    if on is not None:
        s = on[(on["model"] == "logistic")]
        out["onset_climate"] = [{"horizon_weeks": int(r.h), "features": r.features, "auc": _r(r.AUC, 3),
                                 "auc_change_vs_cases_only": _r(r.AUC_diff_vs_cases, 3)} for r in s.itertuples()]
        out["sources"]["onset_climate"] = str(ONSET_RESULTS.relative_to(C.ROOT))
    return out
