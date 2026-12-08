"""
Two-site monthly panel: icddr,b Dhaka (urban) and Matlab (rural) hospitals.

Source: Das et al. (2023) Sci Rep 13:6411, Supplementary Table 3 — monthly
counts of culture-confirmed V. cholerae, 2000–2021, for both sites.

Data notes that matter for modelling:
    - Dhaka counts come from a 2% systematic sample of diarrhoea patients
      (4% before 1996), so they are a fraction of true hospital cases.
    - Matlab counts cover residents of the HDSS villages only.
    - 2020–2021 counts are depressed by COVID-19 lockdowns; `covid_period`
      lets models account for that.

Expected input (CSV or Excel), either layout:
    long:  site, year, month, cholera_cases
    wide:  year, month, dhaka, matlab
Month may be a number (1–12) or a name ("Jan", "January").
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import DATA_PROCESSED, DATA_RAW, STUDY_SITES

logger = logging.getLogger(__name__)

TARGET_COL = "cholera_cases"

# Supplementary Table 3 of Das et al. (2023) is NOT split by site: it is one
# monthly series for "Dhaka and Matlab Hospital" whose total (8,222) matches
# the Dhaka count (8,221). It is loaded as site "combined"; climate for it is
# taken at the Dhaka coordinates.
COMBINED_SITE = "combined"
ALLOWED_SITES = set(STUDY_SITES) | {COMBINED_SITE}
_MONTHS = {m.lower(): i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}

# Inclusive window flagged as COVID-affected (lockdown from late March 2020).
COVID_START = pd.Timestamp("2020-04-01")
COVID_END = pd.Timestamp("2021-12-01")


def _parse_month(value) -> int:
    if isinstance(value, (int, np.integer)) or (isinstance(value, float) and value.is_integer()):
        m = int(value)
    else:
        key = str(value).strip().lower()[:3]
        if key.isdigit():
            m = int(key)
        elif key in _MONTHS:
            m = _MONTHS[key]
        else:
            raise ValueError(f"Unrecognised month: {value!r}")
    if not 1 <= m <= 12:
        raise ValueError(f"Month out of range: {value!r}")
    return m


def _read_any(path: Path) -> pd.DataFrame:
    if path.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(path)
    return pd.read_csv(path)


def load_icddrb_monthly(path: str | Path) -> pd.DataFrame:
    """
    Load and validate monthly cholera counts for the two sites.

    Returns a long DataFrame: site, date (month start), year, month, cholera_cases.
    Raises ValueError on duplicates, unknown sites, negative or non-integer counts.
    """
    path = Path(path)
    raw = _read_any(path)
    raw.columns = [str(c).strip().lower().replace(" ", "_") for c in raw.columns]

    if {"site", "year", "month"}.issubset(raw.columns):
        value_col = next(
            (c for c in (TARGET_COL, "cases", "count", "v_cholerae") if c in raw.columns), None)
        if value_col is None:
            raise ValueError(f"No count column found in {path.name}: {list(raw.columns)}")
        df = raw[["site", "year", "month", value_col]].rename(columns={value_col: TARGET_COL})
    elif {"year", "month"}.issubset(raw.columns) and set(STUDY_SITES).issubset(raw.columns):
        df = raw.melt(id_vars=["year", "month"], value_vars=list(STUDY_SITES),
                      var_name="site", value_name=TARGET_COL)
    else:
        raise ValueError(
            f"{path.name}: expected columns (site, year, month, cholera_cases) "
            f"or (year, month, {', '.join(STUDY_SITES)}); got {list(raw.columns)}")

    df = df.dropna(subset=[TARGET_COL]).copy()
    df["site"] = df["site"].astype(str).str.strip().str.lower()
    unknown = set(df["site"]) - ALLOWED_SITES
    if unknown:
        raise ValueError(f"Unknown site(s): {sorted(unknown)}; expected {sorted(ALLOWED_SITES)}")

    df["year"] = df["year"].astype(int)
    df["month"] = df["month"].map(_parse_month)
    counts = pd.to_numeric(df[TARGET_COL], errors="raise")
    if (counts < 0).any() or not np.allclose(counts, counts.round()):
        raise ValueError("Counts must be non-negative integers.")
    df[TARGET_COL] = counts.round().astype(int)

    dup = df.duplicated(["site", "year", "month"])
    if dup.any():
        raise ValueError(f"Duplicate site-month rows: {df[dup].head().to_dict('records')}")

    df["date"] = pd.to_datetime(dict(year=df["year"], month=df["month"], day=1))
    df = df.sort_values(["site", "date"]).reset_index(drop=True)

    for site, g in df.groupby("site"):
        full = pd.date_range(g["date"].min(), g["date"].max(), freq="MS")
        missing = full.difference(g["date"])
        if len(missing):
            logger.warning("%s: %d missing months (e.g. %s)", site, len(missing),
                           [d.strftime("%Y-%m") for d in missing[:5]])
    logger.info("Loaded %d site-months from %s", len(df), path.name)
    return df[["site", "date", "year", "month", TARGET_COL]]


INDEX_COLS = ("nino34_anom", "dmi")
DEFAULT_INDEX_LAGS = list(range(1, 8))   # literature: ENSO/IOD effects at ~4–7 months


def add_index_lags(indices: pd.DataFrame, lags: list[int] | None = None) -> pd.DataFrame:
    """
    Lag basin-scale climate indices (one value per month, no site).

    Lags are computed on the full index table BEFORE merging, so early study
    months can use pre-study index values (the table should start >= max lag
    months before the first case month). Lag k at month t = index at t-k,
    which is known at forecast time.
    """
    lags = lags or DEFAULT_INDEX_LAGS
    idx = indices.sort_values(["year", "month"]).reset_index(drop=True).copy()
    out = idx[["year", "month"]].copy()
    for col in INDEX_COLS:
        if col not in idx.columns:
            continue
        for k in lags:
            out[f"{col}_lag_{k}"] = idx[col].shift(k)
    return out


def build_two_site_panel(
    cases: pd.DataFrame,
    climate: pd.DataFrame | None = None,
    is_synthetic: bool = False,
    indices: pd.DataFrame | None = None,
    index_lags: list[int] | None = None,
) -> pd.DataFrame:
    """
    Merge monthly cases with monthly site climate (site, year, month, ...),
    optional lagged ENSO/IOD indices (year, month, nino34_anom, dmi), and add
    the COVID flag. Months without climate keep NaN values.
    """
    panel = cases.copy()
    if indices is not None and not indices.empty:
        panel = panel.merge(add_index_lags(indices, index_lags), on=["year", "month"], how="left")
    if climate is not None and not climate.empty:
        clim_cols = [c for c in climate.columns if c not in ("site", "year", "month", "date")]
        panel = panel.merge(climate[["site", "year", "month"] + clim_cols],
                            on=["site", "year", "month"], how="left")
        n_missing = panel[clim_cols].isna().any(axis=1).sum()
        if n_missing:
            logger.warning("%d site-months have missing climate values.", n_missing)
    # Trailing 12-month mean of cases (incl. current month): the recent level,
    # known at forecast time. Used for level-relative targets.
    panel = panel.sort_values(["site", "date"])
    panel["level_12m"] = panel.groupby("site")[TARGET_COL].transform(
        lambda x: x.rolling(12, min_periods=6).mean())
    panel["covid_period"] = panel["date"].between(COVID_START, COVID_END).astype(int)
    panel["is_synthetic_benchmark"] = int(is_synthetic)
    return panel.sort_values(["site", "date"]).reset_index(drop=True)


def generate_synthetic_two_site(
    start_year: int = 2000, end_year: int = 2021, seed: int = 0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Synthetic stand-in with the same schema as the real data, for testing the
    pipeline only. Bimodal seasonality (Apr–May and Sep–Oct peaks), rainfall
    effect at a 1–2 month lag, Dhaka ~4x Matlab. NOT for any reported result.
    """
    rng = np.random.default_rng(seed)
    dates = pd.date_range(f"{start_year}-01-01", f"{end_year}-12-01", freq="MS")
    case_rows, clim_rows = [], []
    for site, scale in (("dhaka", 30.0), ("matlab", 8.0)):
        m = dates.month.to_numpy()
        rain = np.clip(250 * np.exp(-((m - 7.5) ** 2) / 4) + rng.gamma(2, 15, len(m)), 0, None)
        temp = 26 + 3.5 * np.sin(2 * np.pi * (m - 4) / 12) + rng.normal(0, 0.6, len(m))
        rh = 70 + 12 * np.exp(-((m - 7.5) ** 2) / 6) + rng.normal(0, 2, len(m))
        season = np.exp(-((m - 4.5) ** 2) / 1.5) + 0.8 * np.exp(-((m - 9.5) ** 2) / 1.5)
        rain_lag = np.r_[np.full(1, rain.mean()), rain[:-1]]
        lam = scale * (0.4 + season + 0.002 * (rain_lag - rain.mean()).clip(-100, None) / 1.0)
        cases = rng.poisson(np.clip(lam, 0.5, None))
        for d, c, r, t, h in zip(dates, cases, rain, temp, rh):
            case_rows.append({"site": site, "year": d.year, "month": d.month, TARGET_COL: int(c)})
            clim_rows.append({"site": site, "year": d.year, "month": d.month,
                              "precipitation_mm": round(float(r), 1),
                              "temp_c": round(float(t), 2), "rh_pct": round(float(h), 1)})
    cases_df = pd.DataFrame(case_rows)
    cases_df["date"] = pd.to_datetime(dict(year=cases_df.year, month=cases_df.month, day=1))
    return cases_df[["site", "date", "year", "month", TARGET_COL]], pd.DataFrame(clim_rows)


DEFAULT_CASES_PATH = DATA_RAW / "icddrb_monthly_cholera.csv"
DEFAULT_PANEL_PATH = DATA_PROCESSED / "two_site_panel.csv"
