# Step 1 - clean every raw source into data/interim and run data-quality checks.
import numpy as np
import pandas as pd

import config as C
from cholerawatch import io

report = []


def check(cond, msg):
    report.append(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        print("WARNING:", msg)


# 1. weekly cholera + Dhaka station weather (target series)
wk = io.load_weekly_cholera(C.RAW_WEEKLY)
gaps = wk["week_start"].diff().dt.days.dropna()
check((gaps == 7).all(), f"weekly series is continuous ({len(wk)} weeks, "
      f"{wk.week_start.min().date()} to {wk.week_start.max().date()})")
check(wk["week_start"].is_unique, "no duplicate weeks")
check((wk["cases"] >= 0).all(), "case counts non-negative")
check(wk.isna().sum().sum() == 0, "no missing values in cases/weather")
check(wk["rain"].between(0, 1500).all() and wk["temp_mean"].between(5, 40).all()
      and wk["humidity"].between(10, 100).all(), "weather values in physical ranges")
wk.to_csv(C.INTERIM / "cholera_weather_weekly.csv", index=False)

# 2. official monthly totals (used only to cross-check the weekly file)
mo = io.load_monthly_cholera(C.RAW_MONTHLY)
mo.to_csv(C.INTERIM / "cholera_monthly_official.csv", index=False)
wk_by_year = wk.groupby(wk.week_start.dt.year)["cases"].sum()
mo_by_year = mo.groupby(mo.month.dt.year)["cases"].sum()
common = wk_by_year.index.intersection(mo_by_year.index)[:-1]  # last year partial
rel = (wk_by_year[common] - mo_by_year[common]).abs() / mo_by_year[common]
check(rel.max() < 0.05, f"weekly and official monthly yearly totals agree (max diff {rel.max():.1%})")

# 3. serotype shares per year
se = io.load_serotype(C.RAW_SEROTYPE)
check(se["ogawa_share"].between(0, 1).all(), f"serotype shares valid ({se.year.min()}-{se.year.max()})")
se.to_csv(C.INTERIM / "serotype_yearly.csv", index=False)

# 4. climate indices
idx = io.load_psl_monthly(C.RAW_NINO34, "nino34")
idx = idx.merge(io.load_psl_monthly(C.RAW_ONI, "oni"), on="month", how="outer")
idx = idx.merge(io.load_psl_monthly(C.RAW_DMI, "dmi"), on="month", how="outer")
idx = idx[(idx.month >= "1990-01-01")].sort_values("month").reset_index(drop=True)
sub = idx[(idx.month >= "1995-01-01") & (idx.month <= "2024-07-01")]
check(sub[["nino34", "oni", "dmi"]].notna().all().all(), "climate indices complete for 1995-2024")
check(sub["nino34"].between(-4, 4).all() and sub["dmi"].between(-3, 3).all(), "climate indices in plausible range")
idx.to_csv(C.INTERIM / "climate_indices_monthly.csv", index=False)

# 5. river discharge (GloFAS weekly means)
q = io.load_glofas_weekly(C.RAW_GLOFAS)
qq = q.dropna()
check(qq["week_start"].min() <= pd.Timestamp("1997-02-01"), f"GloFAS starts {qq.week_start.min().date()}")
check((qq[["q_brahmaputra", "q_ganges", "q_meghna"]] > 0).all().all(), "discharge strictly positive")
check(qq["q_brahmaputra"].max() > 50000, "Brahmaputra cell is the main channel (peak > 50,000 m3/s)")
q.to_csv(C.INTERIM / "river_discharge_weekly.csv", index=False)

(C.INTERIM / "data_quality_report.txt").write_text("\n".join(report) + "\n")
print("\n".join(report))
print(f"\nInterim files written to {C.INTERIM}")
