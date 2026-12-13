# Parsers for each raw source.
import calendar
import numpy as np
import pandas as pd


def load_weekly_cholera(path):
    # icddr,b Dhaka DDSS weekly cholera cases with Dhaka station weather (Monir et al., 2026).
    df = pd.read_csv(path, index_col=0)
    df = df.rename(columns={"week": "week_start", "Cholera_case": "cases"})
    df["week_start"] = pd.to_datetime(df["week_start"])
    keep = ["week_start", "iso_year", "iso_week", "cases",
            "AvgT", "MaxT", "MinT", "MLSP", "Rainfall", "RH"]
    df = df[keep].rename(columns={"AvgT": "temp_mean", "MaxT": "temp_max", "MinT": "temp_min",
                                  "MLSP": "pressure", "Rainfall": "rain", "RH": "humidity"})
    return df.sort_values("week_start").reset_index(drop=True)


def load_monthly_cholera(path):
    df = pd.read_csv(path)
    month_num = {m: i for i, m in enumerate(calendar.month_abbr) if m}
    df["month"] = pd.to_datetime(dict(year=df["dovy"], month=df["dovm"].map(month_num), day=1))
    return df.rename(columns={"total_cholera_cases": "cases"})[["month", "cases"]]


def load_serotype(path):
    # Yearly isolates by serotype -> shares per year.
    df = pd.read_csv(path)
    df["pathogen"] = df["pathogen"].str.strip().str.lower()

    def group(p):
        if "ogawa" in p:
            return "ogawa"
        if "inaba" in p:
            return "inaba"
        if "o139" in p:
            return "o139"
        return "other"
    df["group"] = df["pathogen"].map(group)
    wide = df.pivot_table(index="year", columns="group", values="Cases", aggfunc="sum", fill_value=0)
    for c in ("ogawa", "inaba", "o139"):
        if c not in wide:
            wide[c] = 0
    tot = wide.sum(axis=1)
    out = pd.DataFrame({
        "year": wide.index,
        "isolates_total": tot.values,
        "ogawa_share": (wide["ogawa"] / tot).values,
        "o139_share": (wide["o139"] / tot).values,
    })
    return out.reset_index(drop=True)


def load_psl_monthly(path, name):
    # Parse a NOAA PSL fixed-width monthly file (first line: start/end year; rows: year + 12 values).
    lines = open(path).read().splitlines()
    start, end = (int(x) for x in lines[0].split()[:2])
    records, missing = [], None
    for ln in lines[1:]:
        tok = ln.split()
        if len(tok) == 13 and tok[0].lstrip("-").isdigit() and start <= int(tok[0]) <= end:
            yr = int(tok[0])
            for m, v in enumerate(tok[1:], start=1):
                records.append((pd.Timestamp(yr, m, 1), float(v)))
        elif len(tok) == 1 and missing is None and records:
            try:
                missing = float(tok[0])
            except ValueError:
                pass
    df = pd.DataFrame(records, columns=["month", name])
    if missing is not None:
        df.loc[np.isclose(df[name], missing), name] = np.nan
    df.loc[df[name] < -90, name] = np.nan  # any other sentinel such as -99.99 / -9999
    return df


def load_glofas_weekly(path):
    df = pd.read_csv(path, comment="#", parse_dates=["week_start"])
    df = df.rename(columns={"brahmaputra_mean": "q_brahmaputra", "ganges_mean": "q_ganges",
                            "meghna_mean": "q_meghna"})
    return df[["week_start", "n_days", "q_brahmaputra", "q_ganges", "q_meghna"]]
