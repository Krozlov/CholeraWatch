# CholeraWatch: weekly cholera forecasting and early warning for Dhaka

A leak-free pipeline that forecasts weekly culture-confirmed cholera cases at icddr,b Dhaka Hospital 1, 2, 4 and 8 weeks ahead, gives calibrated prediction intervals and the probability of an outbreak week, chooses an alarm line that keeps missed outbreaks rare, and tests whether weather, flooding and El Nino help. Data: **1,492 weekly counts (1996-2024)** with Dhaka weather, GloFAS river discharge, ENSO/IOD indices and yearly serotype data.

The results feed a FastAPI backend, a React dashboard and a chatbot (Qwen 2.5 via Ollama with retrieval over curated documents and the project's own findings).

## How to run

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows (PowerShell);  source .venv/bin/activate on Linux/macOS
pip install -r requirements.txt
python run_all.py                 # whole pipeline, about 15-30 minutes on a laptop CPU
```

| # | Script | Output |
|---|---|---|
| 01 | `01_preprocess.py` | cleans each raw source into `data/interim/`, writes `data_quality_report.txt` (12 checks) |
| 02 | `02_build_dataset.py` | merges sources into `data/processed/weekly_base.csv`; builds `features_h{1,2,4,8}.csv`; leakage check |
| - | `tests/test_no_leakage.py` | 5 automated leakage guards |
| 03 | `03_model_selection.py` | model selection: every candidate forecasts each year 2011-2018 from earlier years only (rolling origin); the best one per horizon is chosen -> `results/selection/` |
| 04 | `04_final_model.py` | final test: the chosen model is fitted on 1996-2018, frozen and scored once on 2019-2024; overfitting checks; live forecast -> `results/final/` |
| 05 | `05_monthly_comparison.py` | weekly vs monthly modelling for next month's total -> `results/monthly_comparison/` |
| 06 | `06_alarm_threshold.py` | chooses the outbreak alarm line automatically; compares with a simple rule -> `results/alarm_threshold/` |
| 07 | `07_climate_flood_analysis.py` | association of cholera with weather, flooding and ENSO; do they improve outbreak-onset warning? -> `results/climate_flood/` |
| 08 | `08_warning_comparison.py` | final comparison of all warning methods on the same test weeks -> `results/warning_comparison/` |

Raw data are in `data/raw/` (committed); `data/raw/README_SOURCES.md` lists every file and where it came from.

## Web app and chatbot

```bash
uvicorn app.api.main:app --reload --port 8000        # API
cd app/dashboard && npm install && npm run dev        # dashboard on http://localhost:5173
python scripts/build_findings_source.py               # findings document for the chatbot (after run_all.py)
python chatbot.py --build-index                       # vector store; then python chatbot.py to chat
python scripts/update_live.py                         # latest weather, ENSO/IOD and river flow for the Outlook page
pytest -q                                             # all tests
```

| Endpoint | What it serves |
|---|---|
| `/api/weekly/history` | weekly cases with weather, and the 2019-2024 hold-out forecasts and alarms |
| `/api/weekly/forecast` | forecasts 1, 2, 4 and 8 weeks after the last observed week, with the recommended alarm |
| `/api/weekly/findings` | model selection, hold-out test, alarm, warning comparison and climate results |
| `/api/live/outlook` | seasonal outlook for the coming months plus live conditions |
| `/api/chat` | chatbot answer with cited sources |
| `/api/district-annual`, `/api/boundaries`, `/api/worldbank` | District map and World Bank pages |

Dashboard pages: **Outlook** (usual level for the coming months, live conditions, last model forecast), **History** (seasonality and trend), **Model** (forecasts, hold-out chart, alarm), **Evidence** (model comparison, warning systems, climate results), **Ask** (chatbot), **Methods**, **District map** (yearly district counts 2017-2020, descriptive only) and **World Bank** (projects next to the districts with most cholera).

The chatbot answers only from `sources/` (WHO fact sheet, Bangladesh epidemiology, Das et al. 2023, World Bank project summary, and `cholerawatch_findings.md` built from this project's results), plus the model's forecast and the live outlook for questions about forecasts or the present. It refuses personal medical or financial advice. Evaluate it with `python scripts/evaluate_rag.py run --questions data/eval/rag_eval_questions_v2.jsonl`.

Deployment to the GPU server: `.\scripts\deploy_ngw.ps1` on your PC, then `bash scripts/ngw_server.sh start` on the server (see the script headers).

## Models

Persistence, seasonal naive and a 4-week moving average serve as baselines. The forecasting models are a Poisson GLM (case history and season), gradient boosting with Poisson loss (four feature sets: cases only, + weather, + river discharge, all), ARIMA(1,1,1) with yearly Fourier terms, and an equal-weight ensemble of GLM, gradient boosting and ARIMA. Every model predicts a mean count. A negative binomial distribution, whose dispersion is estimated on held-out weeks, turns that mean into intervals and outbreak probabilities.

**How the final model is chosen.** The test years 2019-2024 are set aside first. Every candidate (the baselines, the GLM with 3 settings, gradient boosting with 4 input sets and 8 settings each, ARIMA and the ensemble of the best GLM, best gradient boosting and ARIMA) then forecasts each year 2011-2018 from a model trained on earlier years only (rolling origin). The candidate with the lowest Poisson deviance is chosen for each horizon. The baselines are reported for comparison and never chosen. The chosen model is fitted on 1996-2018, frozen and scored once on 2019-2024.

## Results

### 1. Weekly forecasts

**Model selection, 2011-2018** (418 weeks per model, re-fitted yearly, `03_model_selection.py`). Chosen model per horizon:

| Horizon | Chosen model | MAE (cases/week) | R² | Persistence MAE | vs persistence (Diebold-Mariano p) | vs seasonal naive (p) | 80% interval coverage |
|---|---|---|---|---|---|---|---|
| 1 week | Ensemble | 2.50 | 0.61 | 2.75 | < 0.001 | < 0.001 | 0.84 |
| 2 weeks | Ensemble | 2.93 | 0.48 | 3.36 | < 0.001 | < 0.001 | 0.83 |
| 4 weeks | Ensemble | 3.41 | 0.30 | 4.33 | < 0.001 | 0.03 | 0.84 |
| 8 weeks | ARIMA + Fourier | 3.42 | 0.25 | 5.37 | < 0.001 | 0.07 | 0.84 |

The ensemble, ARIMA and the GLM were close at every horizon (`results/selection/metrics_overall.csv` has the best setting of every model, `selection_scores.csv` every setting). Gradient boosting with weather, river flow or all data was never better than gradient boosting on case history alone by more than 1%, and was worse at 4 and 8 weeks.

**Strict hold-out 2019-01 to 2024-07** (291 weeks, never used for any choice, model frozen):

| Horizon | Chosen model | Train MAE | Test MAE | Test R² | 80% / 90% coverage | Persistence MAE |
|---|---|---|---|---|---|---|
| 1 week | Ensemble | 2.87 | 2.89 | 0.68 | 0.78 / 0.88 | 2.98 |
| 2 weeks | Ensemble | 3.18 | 3.48 | 0.52 | 0.76 / 0.86 | 3.56 |
| 4 weeks | Ensemble | 3.59 | 4.18 | 0.27 | 0.74 / 0.84 | 4.54 |
| 8 weeks | ARIMA + Fourier | 4.81 | 5.10 | -0.13 | 0.67 / 0.80 | 5.84 |

If parameters are re-estimated every January (the configuration stays fixed), 1-week coverage is 0.80 / 0.89. In the 2019-2024 window alone, the gain over persistence is not significant (p = 0.3-0.7). The 2011-2018 comparison, where it is significant, is the stronger evidence.

**Next month's total** (283 months, 2001-2024): summing the weekly forecasts gives MAE 15.1 and R² 0.46. A monthly seasonal SARIMA gives MAE 15.9 and R² 0.39 (difference not significant, p = 0.24). Weekly modelling helps mainly at weekly resolution.

### 2. Outbreak alarm (`06_alarm_threshold.py`)

An above-normal week is one with more cases than the 90th percentile of the previous five years. Because a missed outbreak costs more than a false alarm, the alarm line was chosen automatically by a rule fixed in advance: **catch at least 80% of above-normal weeks on 2011-2018 forecasts**, with the fewest false alarms. The line was then applied unchanged to 2019-2024.

| Horizon | Alarm line (bootstrap 90% range) | TP | FN | FP | TN | Caught (95% CI) | False alarms/yr | Alarms that were real |
|---|---|---|---|---|---|---|---|---|
| 1 week | 23% (13-26%) | 23 | 9 | 16 | 243 | 72% (55-84%) | 2.9 | 59% |
| 2 weeks | 12% (8-24%) | 23 | 9 | 37 | 222 | 72% (55-84%) | 6.6 | 38% |
| 4 weeks | 6% (1-16%) | 27 | 5 | 76 | 183 | 84% (68-93%) | 13.6 | 26% |
| 8 weeks | 10% (2-19%) | 26 | 6 | 80 | 179 | 81% (65-91%) | 14.3 | 25% |

**What the 1-week alarm actually adds.** The 32 outbreak weeks belong to 10 separate outbreaks:

| 1 week ahead, 2019-2024 | Outbreak weeks caught | False alarms/yr | First week of an outbreak caught | Later weeks caught | Outbreaks with any alarm |
|---|---|---|---|---|---|
| Model (line 23%) | 23/32 | 2.9 | **1/10** | 22/22 | 5/10 |
| Simple rule: alarm if this week is already above the line | 22/32 | 1.8 | 0/10 | 22/22 | 5/10 |

Most caught weeks are continuing weeks of an outbreak already underway, which a simple rule also flags. The count model alone warned of only 1 of 10 outbreak *starts*, which is why the onset model in step 7 is needed.

### 3. Weather, flooding and ENSO (`07_climate_flood_analysis.py`)

**Association (research question).** Negative binomial regression of weekly cases on each exposure at lags of 0-8 weeks (ENSO 0-26), adjusted for season, long-term trend, COVID-19 and last week's cases, with Benjamini-Hochberg correction over 77 tests. Significant after correction:

| Exposure | Lag | Rate ratio (95% CI) | Meaning |
|---|---|---|---|
| Rainfall, weekly | 1 week | 1.07 (1.04-1.10) per 59 mm | more rain -> about 7% more cases the next week |
| Rainfall, 4-week total | 0-1 week | 1.12 (1.07-1.17) per 159 mm | wetter month -> about 12% more cases |
| Heavy-rain week (top 5%) | 1 week | 1.21 (1.07-1.37) | about 21% more cases the week after very heavy rain |
| Temperature | 0 weeks | 1.18 (1.07-1.29) per 4 °C | warmer-than-usual weeks have more cases |

Not significant after correction: humidity, river discharge, flood-level discharge (rate ratio 1.09 in the same week, p = 0.04 before correction), ENSO. **So rainfall and temperature are associated with cholera at the weekly scale, beyond what season explains.** These are short-lag effects, which monthly data would average away. Because seasonality is modelled with smooth terms, some residual seasonal timing could contribute to the same-week temperature effect.

**Early warning of outbreak onsets.** Classifiers predicting whether an outbreak will *start* (at-risk weeks only), re-fitted yearly and tested 2006-2024 (33 onsets at 1 week ahead):

| Features (logistic model, 1 week ahead) | ROC-AUC | Change vs cases only (95% CI) |
|---|---|---|
| Case history only | 0.902 | - |
| + weather | 0.893 | -0.009 (-0.016 to -0.003) |
| + flood | 0.889 | -0.013 (-0.024 to +0.001) |
| + ENSO/IOD | 0.897 | -0.005 (-0.018 to +0.004) |
| + all climate | 0.861 | -0.041 (-0.071 to -0.015) |

The pattern is the same at 2 and 4 weeks and for gradient boosting: **adding weather, flood or ENSO data never improved onset warning, and adding all of them made it significantly worse.** The rainfall and temperature effects are real but small (7-21%). Recent case counts already reflect them, and the extra inputs add noise.

A dedicated onset model (case history only) does warn of more starts than the count model. With its alarm line fixed on 2006-2018 at a 5% false-alarm rate, it warned of **4 of 10** onsets in 2019-2024 at 2.1 false alarms/yr. At a 10% rate it warned of **5 of 10** at 4.5/yr. Adding climate data did not raise either number.

### 4. Final comparison of early-warning methods (`08_warning_comparison.py`)

All methods are scored 1 week ahead on the same 291 test weeks (2019-01 to 2024-07: 32 outbreak weeks in 10 outbreaks). Every alarm line was fixed on earlier years. The onset model is the logistic regression from step 7 (case history only), used while cases are below the line. The combined system uses the onset model while cases are normal and the main model while an outbreak is underway.

| Method | TP | FN | FP | TN | Outbreak weeks caught (95% CI) | Specificity | Precision | False-alarm weeks/yr | Outbreak starts warned | Continuing weeks caught | Outbreaks with any alarm |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Simple rule (this week above the line) | 22 | 10 | 10 | 249 | 69% (51-82%) | 96.1% | 69% | 1.8 | 0/10 | 22/22 | 5/10 |
| Main model (line 23%) | 23 | 9 | 16 | 243 | 72% (55-84%) | 93.8% | 59% | 2.9 | 1/10 | 22/22 | 5/10 |
| Main model, default 50% line | 20 | 12 | 5 | 254 | 62% (45-77%) | 98.1% | 80% | 0.9 | 1/10 | 19/22 | 3/10 |
| Onset model only (5% line) | 4 | 28 | 12 | 247 | 12% (5-28%) | 95.4% | 25% | 2.1 | 4/10 | 0/22 | 4/10 |
| **Combined: onset (5%) + main** | **26** | **6** | **20** | **239** | **81% (65-91%)** | **92.3%** | **57%** | **3.6** | **4/10** | **22/22** | **7/10** |
| Combined: onset (10%) + main | 27 | 5 | 33 | 226 | 84% (68-93%) | 87.3% | 45% | 5.9 | 5/10 | 22/22 | 7/10 |

The combined system (5% line) catches the most outbreak weeks (26 of 32) and warns of 4 of 10 starts instead of 1, at 3.6 false-alarm weeks a year against 2.9 for the main model. The differences between the main model, the combined system and the simple rule are small and not statistically significant on 10 outbreaks (McNemar p = 0.25-1.0). The onset model on its own is not a usable alarm, because it ignores outbreaks already underway. See `results/figures/warning_comparison_timeline.png` and the per-week log `results/warning_comparison/weekly_alarm_log_2019_2024.csv`.

## Summary

* Calibrated 1-2 week forecasts are possible from weekly surveillance (test R² 0.52-0.68) and beat persistence significantly on 2011-2018 (about 9% lower error at 1 week). On 2019-2024 alone the margin is small and not significant.
* The combined alarm catches 81% of above-normal weeks at 1 week ahead with 3.6 false alarms a year. Most caught weeks are continuing weeks. Outbreak starts are warned 4 times out of 10 (1 of 10 by the count model alone).
* Forecasts beyond 2 weeks have little skill.
* Rainfall (lag 0-1 week), heavy rain and temperature are significantly associated with weekly cholera, but none of the weather, flood or ENSO data improves forecasts or onset warning. Predicting outbreak starts would need data that moves before hospital cases (suspected cases, ORS sales, wastewater, more sites).

## Overfitting and leakage controls

* Every training target is dated before every test target; features at an origin week use only data up to that week (verified by scrambling all future values). Climate indices are lagged by their publication delay, serotype by one year, and flood and heavy-rain flags use past-only thresholds.
* Settings, model choice and alarm lines were all chosen on 2011-2018 forecasts; 2019-2024 was scored once.
* Training and test error are close (1-week MAE: train 2.87, validation 2011-2018 2.50, test 2.89). The learning curve (`results/figures/learning_curve.png`) shows test error falling as training data grows.

## Project layout

```
config.py                  paths, horizons, split dates, API and chatbot settings
01_..08_*.py, run_all.py   forecasting pipeline
cholerawatch/              io.py, features.py, models.py, metrics.py, backtest.py (model code)
                           service.py (serves results), live.py (Outlook page), district.py (District map)
cholerawatch/llm/          chatbot: retrieval, guardrails, forecast and live grounding
chatbot.py                 chatbot in the terminal
app/api/                   FastAPI backend
app/dashboard/             React dashboard (Vite)
scripts/                   findings document, live update, chatbot evaluation, server deployment
sources/                   documents the chatbot answers from
data/raw/                  downloaded source files + README_SOURCES.md
data/eval/                 chatbot test questions
data/boundaries/           district boundaries for the map
data/interim/, processed/  cleaned and merged tables (re-created by the scripts)
results/                   metrics, predictions, figures (committed)
models/                    trained final models (re-created by 04_final_model.py)
tests/                     leakage guards, API, live, district and chatbot tests
PaperNProposal/            project proposal
```

Counts are a 2% systematic sample of Dhaka Hospital diarrhoea patients; they track hospital cholera activity, not population totals.
