# Point, probabilistic and classification metrics, plus forecast-comparison tests.
import numpy as np
from scipy import stats
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss

from .models import nb_interval, nb_exceed_prob, nb_crps


def point_metrics(y, p, y_seasonal_naive=None):
    y, p = np.asarray(y, float), np.asarray(p, float)
    e = p - y
    out = {
        "MAE": float(np.mean(np.abs(e))),
        "RMSE": float(np.sqrt(np.mean(e ** 2))),
        "R2": float(1 - np.sum(e ** 2) / np.sum((y - y.mean()) ** 2)),
        "Bias": float(np.mean(e)),
        "Spearman": float(stats.spearmanr(y, p).statistic),
        "PoissonDev": float(np.mean(2 * (np.where(y > 0, y * np.log(np.where(y > 0, y, 1) / np.clip(p, 1e-6, None)), 0) - (y - p)))),
    }
    if y_seasonal_naive is not None:
        out["MASE_vs_SN"] = out["MAE"] / float(np.mean(np.abs(np.asarray(y_seasonal_naive, float) - y)))
    return out


def interval_metrics(y, mu, alpha):
    y = np.asarray(y, float)
    res = {}
    for lvl in (0.8, 0.9):
        lo, hi = nb_interval(mu, alpha, lvl)
        res[f"Cov{int(lvl*100)}"] = float(np.mean((y >= lo) & (y <= hi)))
        res[f"Width{int(lvl*100)}"] = float(np.mean(hi - lo))
    res["CRPS"] = float(np.mean(nb_crps(y, mu, alpha)))
    return res


def outbreak_metrics(y, mu, alpha, threshold, prob_cut=0.5):
    # Above-normal week classification from the predictive distribution.
    y = np.asarray(y, float)
    thr = np.broadcast_to(np.asarray(threshold, float), y.shape)
    event = (y > thr).astype(int)
    prob = nb_exceed_prob(mu, alpha, thr)
    pred = (prob >= prob_cut).astype(int)
    tp = int(((pred == 1) & (event == 1)).sum()); fp = int(((pred == 1) & (event == 0)).sum())
    fn = int(((pred == 0) & (event == 1)).sum()); tn = int(((pred == 0) & (event == 0)).sum())
    base_rate = event.mean()
    out = {
        "n_events": int(event.sum()), "event_rate": float(base_rate),
        "ROC_AUC": float(roc_auc_score(event, prob)) if 0 < event.sum() < len(event) else np.nan,
        "PR_AUC": float(average_precision_score(event, prob)) if event.sum() > 0 else np.nan,
        "Brier": float(brier_score_loss(event, prob)),
        "Brier_climatology": float(brier_score_loss(event, np.full(len(event), base_rate))),
        "Accuracy": (tp + tn) / len(event),
        "Accuracy_always_no": float(1 - base_rate),
        "Balanced_accuracy": 0.5 * (tp / max(tp + fn, 1) + tn / max(tn + fp, 1)),
        "Sensitivity": tp / max(tp + fn, 1), "Specificity": tn / max(tn + fp, 1),
        "Precision": tp / max(tp + fp, 1), "TP": tp, "FP": fp, "FN": fn, "TN": tn,
    }
    out["Brier_skill"] = 1 - out["Brier"] / out["Brier_climatology"] if out["Brier_climatology"] > 0 else np.nan
    return out, prob, event


def diebold_mariano(e1, e2, h, loss="abs"):
    # DM test (Harvey-Leybourne-Newbold small-sample version).
    e1, e2 = np.asarray(e1, float), np.asarray(e2, float)
    d = (np.abs(e1) - np.abs(e2)) if loss == "abs" else (e1 ** 2 - e2 ** 2)
    n = len(d)
    dbar = d.mean()
    gamma = [np.sum((d[k:] - dbar) * (d[: n - k] - dbar)) / n for k in range(h)]
    var = (gamma[0] + 2 * sum(gamma[1:])) / n
    if var <= 0:
        return np.nan, np.nan
    dm = dbar / np.sqrt(var)
    k = ((n + 1 - 2 * h + h * (h - 1) / n) / n) ** 0.5
    stat = dm * k
    p = 2 * stats.t.sf(abs(stat), df=n - 1)
    return float(stat), float(p)
