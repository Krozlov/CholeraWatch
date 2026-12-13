# CholeraWatch: Flood-Driven Cholera Risk Forecasting in Bangladesh

A leak-free pipeline that forecasts weekly culture-confirmed cholera cases at icddr,b Dhaka Hospital 1, 2, 4 and 8 weeks ahead, gives calibrated prediction intervals and the probability of an outbreak week, chooses an alarm line that keeps missed outbreaks rare, and tests whether weather, flooding and El Nino help. Data: **1,492 weekly counts (1996-2024)** with Dhaka weather, GloFAS river discharge, ENSO/IOD indices and yearly serotype data.

The results feed a FastAPI backend, a React dashboard and a chatbot (Qwen 2.5 via Ollama with retrieval over curated documents and the project's own findings).

## How to run

Everything below is run from the project folder. Commands for Windows PowerShell are marked; on Linux or macOS use `source .venv/bin/activate` instead of `.venv\Scripts\activate`.

### 1. Set up (once)

```bash
python -m venv .venv
.venv\Scripts\activate                       # Windows PowerShell
pip install -r requirements.txt
pip install -r requirements-distributed.txt  # Ray, only needed for the distributed runs
copy .env.example .env                       # Windows; cp on Linux/macOS. Settings for the chatbot and API
cd app/dashboard                             # dashboard packages (needs Node.js)
npm install
cd ../..
```

Python 3.10 or newer is needed. Raw data are already in `data/raw/` (committed). `data/raw/README_SOURCES.md` lists every file and where it came from.

### 2. Run the pipeline on your PC

```bash
python run_all.py               # every step in order, about 15-30 minutes on a laptop
python run_all.py --workers 4   # the same, with step 3 on 4 Ray workers (use your number of CPU cores)
```

At the end `run_all.py` prints the time of each step. Steps can also be run one by one, in this order:

| # | Script | Output |
|---|---|---|
| 01 | `01_preprocess.py` | cleans each raw source into `data/interim/`, writes `data_quality_report.txt` (12 checks) |
| 02 | `02_build_dataset.py` | merges sources into `data/processed/weekly_base.csv`; builds `features_h{1,2,4,8}.csv`; leakage check |
| - | `tests/test_no_leakage.py` | 5 automated leakage guards |
| 03 | `03_model_selection.py` | model selection: every candidate forecasts each year 2011-2018 from earlier years only (rolling origin); the best one per horizon is chosen -> `results/selection/`. Add `--workers N` to run the model fits on Ray |
| 04 | `04_final_model.py` | final test: the chosen model is fitted on 1996-2018, frozen and scored once on 2019-2024; overfitting checks; live forecast -> `results/final/` |
| 05 | `05_monthly_comparison.py` | weekly vs monthly modelling for next month's total -> `results/monthly_comparison/` |
| 06 | `06_alarm_threshold.py` | chooses the outbreak alarm line automatically; compares with a simple rule -> `results/alarm_threshold/` |
| 07 | `07_climate_flood_analysis.py` | association of cholera with weather, flooding and ENSO; do they improve outbreak-onset warning? -> `results/climate_flood/` |
| 08 | `08_warning_comparison.py` | final comparison of all warning methods on the same test weeks -> `results/warning_comparison/` |
| 09 | `09_strain_serotype_analysis.py` | serotype and genomic lineage figures -> `results/strains_serotypes/` |

After a new run, update what the chatbot knows:

```bash
python scripts/build_findings_source.py   # writes sources/cholerawatch_findings.md from the results
python chatbot.py --build-index           # rebuilds the chatbot's search index
```

### 3. Run the tests on your PC

```bash
pytest -q tests                           # all tests (some are skipped when Ray or Ollama is missing)
python tests/test_no_leakage.py           # only the 5 leakage guards
pytest -q tests/test_parallel.py          # Ray gives exactly the same results as one process
```

Speed tests for the distributed part:

```bash
python 03_model_selection.py                 # step 3, one fit at a time; prints "Total time"
python 03_model_selection.py --workers 4     # step 3 on 4 Ray workers; compare the two times
python scripts/ray_benchmark.py --quick      # Ray with 1, 2, 4, ... workers, 1 week ahead only, a few minutes
python scripts/ray_benchmark.py              # all horizons, plus killing workers mid-run
```

Run timing tests one after another, never at the same time, or they slow each other down.

### 4. Run the dashboard on your PC

The chatbot needs Ollama with `qwen2.5:14b`. Either install Ollama on your PC (`ollama pull qwen2.5:14b`) or use the one on the NGW server through a tunnel, left open in its own window:

```bash
ssh -N -L 11434:127.0.0.1:11434 ngw       # Ollama on the server appears as localhost:11434
```

**Option A, for development** (two windows, the page reloads when you edit the code):

```bash
uvicorn app.api.main:app --reload --port 8000   # window 1: API
cd app/dashboard                                # window 2: dashboard
npm run dev
```

Open http://localhost:5173.

**Option B, one server** (the same way it runs on the server):

```bash
cd app/dashboard
npm run build
cd ../..
uvicorn app.api.main:app --port 8000
```

Open http://localhost:8000. The API serves the built dashboard from `app/dashboard/dist`.

Optional: `python scripts/update_live.py` fetches the latest weather, ENSO/IOD and river flow for the Outlook page. `python chatbot.py` chats in the terminal.

### 5. Run on the NGW server

**Once: SSH access.** Add this to `C:\Users\<you>\.ssh\config` (save it without a `.txt` extension), with your own user name:

```
Host ngw
    HostName i.pt-ngw.com
    Port 225
    User <username>
    IdentityFile ~/.ssh/id_ed25519
```

`ssh ngw` should then log in. To stop typing the password every time, copy your key to the server once (PowerShell):

```powershell
type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh ngw "mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
```

The password is only typed at the prompt. Never put it in `.env` or any file.

**Copy the project to the server.** Commit first, because only committed files are copied. Then, on your PC:

```powershell
.\scripts\deploy_ngw.ps1
```

It builds the dashboard, copies the code, data and results to `~/CholeraWatch` on the server, and runs `bash scripts/ngw_server.sh setup` there. Setup installs the Python packages (including Ray), updates the live data, builds the chatbot index and runs the tests.

**Run the pipeline and tests on the server:**

```bash
ssh ngw
cd ~/CholeraWatch
source .venv/bin/activate
pytest -q tests                                                  # all tests
nohup python run_all.py > logs/run_all.log 2>&1 &                # whole pipeline in the background
nohup python run_all.py --workers 16 > logs/run_all_ray.log 2>&1 &   # the same with step 3 on Ray
tail -15 logs/run_all.log                                        # check progress (the time table is at the end)
```

`nohup ... &` keeps a run going after you disconnect. Start the second run only after the first has finished. To run both one after the other:

```bash
nohup sh -c "python run_all.py > logs/run_all_noray.log 2>&1; python run_all.py --workers 16 > logs/run_all_ray.log 2>&1" &
```

The Ray benchmark (background, about 20 minutes): `bash scripts/ngw_server.sh ray-bench`, then `bash scripts/ngw_server.sh ray-benchlog`.

Library versions on the server can differ from your PC, which can change close model choices. Results on the server are written to the server's `results/` folder. Running `deploy_ngw.ps1` again copies your committed PC results back.

**Run the dashboard on the server.** Use one of the two ways, not both, because both use port 8000.

Way 1, a single copy:

```bash
bash scripts/ngw_server.sh start     # API + dashboard on the server's 127.0.0.1:8000
bash scripts/ngw_server.sh status
bash scripts/ngw_server.sh stop
```

Way 2, Docker (load balancer + 3 API copies + daily updater, see Distributed systems below):

```bash
bash scripts/ngw_server.sh docker-up       # build and start (stops Way 1 first)
bash scripts/ngw_server.sh docker-status   # shows which copies answer
bash scripts/ngw_server.sh docker-bench    # speed with 1 vs 3 copies and a crashed copy, about 3 minutes
bash scripts/ngw_server.sh docker-down     # stop everything
```

To open it on your PC, keep a tunnel open and browse to http://localhost:8000 (stop any local `uvicorn` on port 8000 first):

```powershell
.\scripts\ngw-tunnel.ps1
```

To give it a public https link that works from any device (Docker way only):

```bash
bash scripts/ngw_server.sh public-up     # prints the https://...trycloudflare.com link
bash scripts/ngw_server.sh public-url    # print the link again
bash scripts/ngw_server.sh public-down   # take it down
```

Anyone with the link can use the chatbot, and the link changes each time it is started.

**The server is shared.** Only touch containers whose names start with `cholerawatch-`, never stop all containers or run `docker system prune`, and do not run timing tests while a benchmark or another heavy job is running.

### All server commands

| `bash scripts/ngw_server.sh ...` | What it does |
|---|---|
| `setup` | Python environment, packages, live data, chatbot index, tests (run by `deploy_ngw.ps1`) |
| `start`, `status`, `stop`, `restart`, `logs` | the single-copy API and dashboard |
| `docker-up`, `docker-status`, `docker-bench`, `docker-down`, `docker-nets` | the Docker deployment |
| `public-up`, `public-url`, `public-down` | public link to the Docker dashboard |
| `ray-bench`, `ray-benchlog` | Ray speed-up and fault-tolerance benchmark |
| `eval`, `evallog` | chatbot evaluation with AI grading (1-2 hours) |
| `update`, `schedule` | refresh live data now, or every day at 06:15 |

## Web app and chatbot

How to start them: see How to run, sections 4 and 5.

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

## Distributed systems

Two parts of CholeraWatch run as distributed systems.

**1. Model selection on Ray workers.** Step 3 trains about 1,250 models (every candidate setting for every horizon and every year 2011-2018, plus the ARIMA fits). Each fit is independent, so `cholerawatch/parallel.py` turns each one into a job that runs either one after another (the default) or as a task on a [Ray](https://www.ray.io/) cluster:

```bash
pip install -r requirements-distributed.txt
python 03_model_selection.py --workers 16          # 16 Ray worker processes on this machine
python 03_model_selection.py --ray-address auto    # a running multi-machine Ray cluster
python run_all.py --workers 16                     # whole pipeline, step 3 on Ray, prints the time of each step
```

The slowest jobs are sent first so the workers finish together, each worker uses one CPU thread, and a job whose worker dies is re-run on another worker (up to 3 times). `scripts/ray_benchmark.py` runs the same jobs in one process (reference), then on 1, 2, 4, 8 and 16 workers, checks that every forecast and every chosen model is identical to the reference, and kills worker processes in the middle of a run to show that the lost jobs are re-run and the result does not change. Results: `results/distributed/ray_*` and `results/figures/ray_speedup.png`. On the NGW server: `bash scripts/ngw_server.sh ray-bench` (background, about 20 minutes; add `--quick` for 1 week ahead only), then `bash scripts/ngw_server.sh ray-benchlog`.

**Measured on the NGW server** (20 cores, `run_all.py` vs `run_all.py --workers 16`, one after the other): step 3 took 140 s without Ray and 21 s with 16 workers (6.6 times faster), with the same chosen models and alarm lines. The whole pipeline went from 442 s to 322 s. The other steps do not use Ray, so the whole run can never be more than about 1.5 times faster (step 3 was 32% of it). Numbers: `results/distributed/run_all_timing.csv`, chart: `results/figures/run_all_timing.png`.

The normal run lets gradient boosting use several CPU threads, which changes its forecasts in the third decimal compared with one thread per worker. The chosen models are the same either way.

**2. Replicated web service with Docker.** `docker-compose.yml` runs an nginx load balancer in front of three API replicas, plus an indexer, a daily updater and an optional Ollama service. Health checks and restart policies bring back a crashed replica while nginx retries the request on another one; every response carries an `X-Served-By` header naming the replica. On the server: `bash scripts/ngw_server.sh docker-up`, `docker-status`, `docker-bench` (runs `scripts/serving_benchmark.py`: throughput with 3 vs 1 replica and a replica crash during load, saved to `results/distributed_serving/`) and `docker-down`. To share the Docker dashboard on a public https link without opening a port, `bash scripts/ngw_server.sh public-up` starts a Cloudflare quick tunnel (container `cholerawatch-public`) and prints the link. `public-url` shows it again and `public-down` removes it. The link changes each time it is started, and anyone who has it can use the chatbot.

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

The ensemble, ARIMA and the GLM were close at every horizon (`results/selection/metrics_overall.csv` has the best setting of every model, `selection_scores.csv` every setting). Gradient boosting with weather, river flow or all data was at most about 1% better than gradient boosting on case history alone and never significantly better. With all climate data it was clearly worse at 4 and 8 weeks.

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
| 1 week | 24% (13-25%) | 23 | 9 | 16 | 243 | 72% (55-84%) | 2.9 | 59% |
| 2 weeks | 12% (8-24%) | 23 | 9 | 37 | 222 | 72% (55-84%) | 6.6 | 38% |
| 4 weeks | 6% (1-16%) | 27 | 5 | 76 | 183 | 84% (68-93%) | 13.6 | 26% |
| 8 weeks | 10% (2-19%) | 26 | 6 | 80 | 179 | 81% (65-91%) | 14.3 | 25% |

**What the 1-week alarm actually adds.** The 32 outbreak weeks belong to 10 separate outbreaks:

| 1 week ahead, 2019-2024 | Outbreak weeks caught | False alarms/yr | First week of an outbreak caught | Later weeks caught | Outbreaks with any alarm |
|---|---|---|---|---|---|
| Model (line 24%) | 23/32 | 2.9 | **1/10** | 22/22 | 5/10 |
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
| Main model (line 24%) | 23 | 9 | 16 | 243 | 72% (55-84%) | 93.8% | 59% | 2.9 | 1/10 | 22/22 | 5/10 |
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
```

Counts are a 2% systematic sample of Dhaka Hospital diarrhoea patients; they track hospital cholera activity, not population totals.
