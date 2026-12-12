# Candidate models for model selection (step 3) and the final hold-out test (step 4).
from .models import Persistence, SeasonalNaive, MovingAverage, PoissonGLM, GBM

GBM_GROUPS = ("AR", "AR+weather", "AR+hydro", "FULL")
GBM_GRID = [dict(learning_rate=lr, max_leaf_nodes=ln, min_samples_leaf=ms, max_iter=250)
            for lr in (0.03, 0.08) for ln in (7, 15) for ms in (25, 60)]
GLM_ALPHAS = (1e-4, 1e-2, 1e-1)

# Simple baselines: reported for comparison, never chosen as the final model
BASELINES = {"Persistence": Persistence, "Seasonal naive": SeasonalNaive, "Moving average (4 wk)": MovingAverage}

CANDIDATES = {f"GLM(alpha={a})": (lambda a=a: PoissonGLM(alpha=a)) for a in GLM_ALPHAS}
for grp in GBM_GROUPS:
    for i, p in enumerate(GBM_GRID):
        CANDIDATES[f"GBM-{grp}#{i}"] = (lambda grp=grp, p=p: GBM(grp, **p))

GLM_NAME = "Poisson GLM (AR + season)"
ARIMA_NAME = "ARIMA(1,1,1) + Fourier"
ENSEMBLE_NAME = "Ensemble (GLM + GBM + ARIMA)"


def gbm_group(config):
    return config.split("-", 1)[1].rsplit("#", 1)[0]


def describe(config):
    # Readable description of a candidate configuration.
    if config.startswith("GLM"):
        return f"Poisson GLM, {config[4:-1]}"
    if config.startswith("GBM"):
        p = GBM_GRID[int(config.rsplit("#", 1)[1])]
        return (f"Gradient boosting ({gbm_group(config)}), learning rate {p['learning_rate']}, "
                f"{p['max_leaf_nodes']} leaves, min leaf {p['min_samples_leaf']}")
    if config == "ARIMA":
        return ARIMA_NAME
    if config == "ENSEMBLE":
        return "Ensemble (average of the best GLM, best gradient boosting and ARIMA)"
    return config
