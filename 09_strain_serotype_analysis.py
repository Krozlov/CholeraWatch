# Step 9 - the biology behind the surges: do serotype switches and new V. cholerae lineages
# line up with bigger cholera years in Dhaka?
#
# Yearly data from the same Figshare deposit as the weekly series (Monir et al., 2026):
#   pathogen_serotype_data.csv  isolates per year by serotype (El Tor Ogawa / Inaba, O139, non-O1), 1996-2024
#   circulating_strains.csv     genomic lineages per year with their proportions (BD-1, BD-1.1, BD-1.2, BD-2 ...), 2004-2024
#
# Questions
#   B1  Serotype switching: in years when the dominant O1 serotype changes (Ogawa <-> Inaba),
#       do cases grow more than in other years? (immunity to one serotype protects less against the other)
#   B2  Lineage diversity: are years with several co-circulating lineages (higher Shannon diversity)
#       bigger cholera years?
#   B3  Lineage turnover: are years in which a new lineage appears bigger than other years?
#
# With about 20-28 yearly points these are exploratory tests: exact permutation tests and Spearman
# correlation, reported with effect sizes. 2024 is a partial year (to July) and is left out of B1.
import json
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import config as C

OUT = C.RESULTS / "strains_serotypes"
OUT.mkdir(parents=True, exist_ok=True)
RNG = np.random.default_rng(C.SEED)
STRAINS = C.RAW / "figshare_monir2026" / "circulating_strains.csv"


def perm_test(a, b, n=20000):
    """Two-sided exact-style permutation test for a difference in means."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    obs = a.mean() - b.mean()
    pooled = np.concatenate([a, b])
    hits = 0
    for _ in range(n):
        RNG.shuffle(pooled)
        hits += abs(pooled[:len(a)].mean() - pooled[len(a):].mean()) >= abs(obs) - 1e-12
    return float(obs), (hits + 1) / (n + 1)


# ----- B1 serotype switching
sero = pd.read_csv(C.RAW_SEROTYPE).pivot_table(index="year", columns="pathogen", values="Cases", aggfunc="sum").fillna(0)
sero = sero.rename(columns={"VC Eltor inaba": "inaba", "VC Eltor ogawa": "ogawa", "VC O139": "o139", "VC non 1": "non_o1"})
sero["o1"] = sero["inaba"] + sero["ogawa"]
sero["inaba_share"] = sero["inaba"] / sero["o1"]
sero["dominant"] = np.where(sero["inaba_share"] > 0.5, "Inaba", "Ogawa")
sero["switch"] = sero["dominant"].ne(sero["dominant"].shift()) & sero["dominant"].shift().notna()
sero["log_growth"] = np.log(sero["o1"] / sero["o1"].shift())          # this year's O1 cases vs last year's
full = sero.loc[1997:2023]                                             # 2024 is partial
sw, nsw = full.loc[full["switch"], "log_growth"], full.loc[~full["switch"], "log_growth"]
b1_diff, b1_p = perm_test(sw, nsw)
nocovid = full.drop(index=[2020, 2021])
b1_diff_nc, b1_p_nc = perm_test(nocovid.loc[nocovid["switch"], "log_growth"], nocovid.loc[~nocovid["switch"], "log_growth"])

# ----- B2 / B3 lineages
st = pd.read_csv(STRAINS)
st.columns = ["year", "cases", "lineages", "props", "label1", "desc1", "label2", "desc2"]


def shannon(props: str) -> float:
    p = np.array([float(x) for x in str(props).replace(" ", "").split(",")])
    p = p[p > 0] / p.sum()
    return float(-(p * np.log(p)).sum())


st["n_lineages"] = st["lineages"].str.split(",").apply(len)
st["diversity"] = st["props"].apply(shannon)
st["multi"] = st["label1"].str.strip().eq("multi types")
st["added"] = st["label2"].str.strip().eq("Lineage_added")
lin = st[st["year"] <= 2023]                                           # 2024 is partial
rho, rho_p = stats.spearmanr(lin["diversity"], lin["cases"])
lin_nc = lin[~lin["year"].isin([2020, 2021])]
rho_nc, rho_p_nc = stats.spearmanr(lin_nc["diversity"], lin_nc["cases"])
b2_diff, b2_p = perm_test(np.log(lin.loc[lin["multi"], "cases"]), np.log(lin.loc[~lin["multi"], "cases"]))
# Cases fell after 2010 for reasons outside the lineage mix, so also adjust for the period (2004-2010 vs 2011-2023)
import statsmodels.formula.api as smf
adj = smf.ols("np.log(cases) ~ diversity + post2010", lin.assign(post2010=(lin["year"] >= 2011).astype(int))).fit()
adj_nc = smf.ols("np.log(cases) ~ diversity + post2010", lin_nc.assign(post2010=(lin_nc["year"] >= 2011).astype(int))).fit()
lin = lin.assign(log_growth=np.log(lin["cases"] / lin["cases"].shift()))
g = lin.dropna(subset=["log_growth"])
b3_diff, b3_p = perm_test(g.loc[g["added"], "log_growth"], g.loc[~g["added"], "log_growth"])

res = {
    "B1_serotype_switch": {
        "years": "1997-2023", "switch_years": [int(y) for y in full.index[full["switch"]]],
        "mean_log_growth_switch": float(sw.mean()), "mean_log_growth_other": float(nsw.mean()),
        "ratio_of_growth": float(np.exp(b1_diff)), "p_permutation": b1_p,
        "without_2020_2021": {"ratio_of_growth": float(np.exp(b1_diff_nc)), "p_permutation": b1_p_nc},
    },
    "B2_lineage_diversity": {
        "years": "2004-2023", "spearman_rho_diversity_vs_cases": float(rho), "p": float(rho_p),
        "without_2020_2021": {"rho": float(rho_nc), "p": float(rho_p_nc)},
        "multi_lineage_years": [int(y) for y in lin.loc[lin["multi"], "year"]],
        "cases_ratio_multi_vs_single": float(np.exp(b2_diff)), "p_permutation": b2_p,
        "adjusted_for_post2010_drop": {"cases_ratio_per_unit_diversity": float(np.exp(adj.params["diversity"])),
                                       "p": float(adj.pvalues["diversity"]),
                                       "without_2020_2021": {"ratio": float(np.exp(adj_nc.params["diversity"])), "p": float(adj_nc.pvalues["diversity"])}},
    },
    "B3_new_lineage": {
        "lineage_added_years": [int(y) for y in g.loc[g["added"], "year"]],
        "ratio_of_growth": float(np.exp(b3_diff)), "p_permutation": b3_p,
    },
}
(OUT / "strain_serotype_results.json").write_text(json.dumps(res, indent=2))
sero.to_csv(OUT / "serotype_yearly.csv")
st.drop(columns=["desc1", "desc2"]).to_csv(OUT / "lineages_yearly.csv", index=False)

# ----- figure: serotype mix and lineage mix against yearly cases
fig, ax = plt.subplots(2, 1, figsize=(9, 6.4), sharex=True, gridspec_kw={"height_ratios": [1, 1]})
yrs = sero.index
ax[0].bar(yrs, sero["ogawa"], color="#1f6fd1", label="Ogawa")
ax[0].bar(yrs, sero["inaba"], bottom=sero["ogawa"], color="#e08a2c", label="Inaba")
for y in full.index[full["switch"]]:
    ax[0].annotate("switch", (y, sero.loc[y, "o1"]), xytext=(0, 4), textcoords="offset points",
                   ha="center", fontsize=7, color="#374151")
ax[0].set_ylabel("O1 isolates per year")
ax[0].set_title("A. Serotype of V. cholerae O1 isolates, icddr,b Dhaka (2024 to July)", fontsize=10, loc="left")
ax[0].legend(frameon=False, fontsize=8)
palette = {"BD-1": "#c7cdd6", "BD-1.1": "#8a94a3", "BD-1.2": "#c9b6e8", "BD-1.2a": "#9b7fd1", "BD-1.2b": "#5b3fa0", "BD-2": "#2f9e8f"}
bottom = np.zeros(len(st))
for name, col in palette.items():
    share = []
    for ls, ps in zip(st["lineages"], st["props"]):
        names = [x.strip() for x in ls.split(",")]
        props = [float(x) for x in str(ps).replace(" ", "").split(",")]
        tot = sum(props)
        share.append(sum(p for n, p in zip(names, props) if n == name) / tot)
    share = np.array(share)
    ax[1].bar(st["year"], share, bottom=bottom, color=col, label=name, width=0.8)
    bottom += share
ax2 = ax[1].twinx()
ax2.plot(st["year"], st["cases"], color="#111827", marker="o", ms=3, lw=1.5, label="cases")
ax2.set_ylabel("Cholera cases per year")
ax[1].set_ylabel("Share of sequenced isolates")
ax[1].set_title("B. Genomic lineages (bars) and yearly cases (line)", fontsize=10, loc="left")
ax[1].legend(frameon=False, fontsize=7, ncol=6, loc="upper center", bbox_to_anchor=(0.5, -0.12))
for a in (ax[0], ax[1], ax2):
    a.spines["top"].set_visible(False)
fig.tight_layout()
fig.savefig(C.FIGURES / "strains_serotypes.png", dpi=200)

b1, b2, b3 = res["B1_serotype_switch"], res["B2_lineage_diversity"], res["B3_new_lineage"]
print(f"B1 serotype switch years {b1['switch_years']}: cases grew {b1['ratio_of_growth']:.2f}x as much as other years "
      f"(p = {b1['p_permutation']:.3f}; without 2020-21: {b1['without_2020_2021']['ratio_of_growth']:.2f}x, p = {b1['without_2020_2021']['p_permutation']:.3f})")
print(f"B2 lineage diversity vs cases: Spearman rho = {rho:.2f} (p = {rho_p:.3f}); without 2020-21 rho = {rho_nc:.2f} (p = {rho_p_nc:.3f}); "
      f"multi-lineage years have {b2['cases_ratio_multi_vs_single']:.2f}x the cases (p = {b2['p_permutation']:.3f}); "
      f"adjusted for the post-2010 drop: {b2['adjusted_for_post2010_drop']['cases_ratio_per_unit_diversity']:.2f}x per unit diversity (p = {b2['adjusted_for_post2010_drop']['p']:.3f})")
print(f"B3 years with a new lineage {b3['lineage_added_years']}: growth {b3['ratio_of_growth']:.2f}x other years (p = {b3['p_permutation']:.3f})")
print(f"Results -> {OUT}")
