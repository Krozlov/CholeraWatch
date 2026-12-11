# CholeraWatch — Project Status, AI Handoff & Checklist

> **Purpose of this file:** the single source of truth for project status. Section **A** is current; sections further down are kept as a dated log. Never paste secret values into this file.

---

## A. Current status (updated 2026-12-11, 19:00)

**Overall: about 95% complete.** The analysis, dashboard and chatbot are built and tested on real data; what remains is mostly evaluation runs, grading, writing and presentation.

| Part | Status | Done | What is left |
|---|---|---|---|
| Real data and pipeline | Monthly icddr,b series (2000–2021) + NASA POWER climate + ENSO/IOD, all verified | ~90% | Per-site/weekly data (icddr,b request), river discharge (needs CDS key) |
| Forecast models and evaluation | Leak-free CV; SARIMA best of 9 models incl. ETS, Prophet, LSTM; interval scoring; climate adds no skill; lag analysis done | ~98% | Re-run only if new data arrives |
| Backend API | `/api/monthly/*` serve real forecasts, backtest and results | ~90% | Old district endpoints still synthetic (labelled) |
| Dashboard | Overview, Trends, Evidence on real data; 4 demo pages labelled | ~85% | Rebuild `dist/` if serving the built version |
| Chatbot (RAG) | Hybrid retrieval, optional reranker, forecast-grounded answers, stricter guardrails; evaluated on 104 questions with blind AI grading (A.7) | ~97% | Optional human spot-check |
| Report and presentation | Full report drafted (Claude Doc), technical report, 4 figures, 4 screenshots | ~60% | Course code, blind grading result, add retrieval comparison, slides |
| Tests | **116 passing** | — | — |

### A.1 Data condition

| Dataset | Size | Status |
|---|---|---|
| Cholera counts (`data/raw/icddrb_monthly_cholera.csv`) | 264 rows (months), 8,222 cases | Real, reconciled to Das et al. 2023 Supp. Table 3. **One pooled series (≈ Dhaka)**, not per site. Jan 2011 and year 2000 derived (flagged). |
| Climate (`data/raw/climate_power_monthly.csv`) | 264 rows | Real, NASA POWER at Dhaka, checksum-verified |
| ENSO/IOD (`data/raw/climate_indices_monthly.csv`) | 288 rows | Real, NOAA PSL, checksum-verified |
| District panel (`data/processed/merged_panel.csv`) | 16,705 rows | **Synthetic** — dashboard demo pages only, never results |
| Chatbot corpus (`sources/`) | 5 documents, 27 chunks | 2 primary (Das 2023 PDF, generated findings); 3 hand-written summaries |

**The bottleneck is the outcome data, not compute.** The model learns from 264 labelled months; every additional predictor (more climate variables, higher-resolution satellite data) is matched to those same 264 labels. In our runs, adding 14 ENSO/IOD features already made forecasts *worse* (overfitting). Large (GB-scale) predictor datasets — hourly ERA5, daily GloFAS, satellite flood maps — would be aggregated back to 264 monthly values per variable, so they cannot add labels and are unlikely to improve accuracy. Training time is not a constraint: the full experiment runs in ~5 minutes on a laptop CPU; the NGW GPU is only needed for Qwen.

**What would genuinely improve accuracy** (in order of expected value):
1. **More outcome rows** — per-site (Dhaka + Matlab) and/or weekly counts from icddr,b (≈ 2× to 8× more labels), or district-week data from DGHS/IEDCR (64 districts × weeks ≈ 100× more). This is where the NGW server and large-data tooling become useful.
2. **One targeted flood variable** — GloFAS river discharge for the Ganges–Brahmaputra–Meghna, aggregated to monthly (needs a free CDS key; raw download is GB-scale and can run on NGW).
3. **Not recommended now:** bulk downloads of other GB-scale datasets, or deep-learning models (CNN/LSTM) — with 264 labels they overfit.

### A.2 Recently completed (2026-12-08 → 2026-12-11)

- [x] Leakage fixes in CV, features and metrics, with regression tests
- [x] Real monthly data pipeline, experiments, SARIMAX test, negative binomial lag analysis, 4 paper figures
- [x] API + dashboard serve real data; invented dashboard content removed; demo pages labelled
- [x] Chatbot: findings source, Das 2023 PDF, pypdf loader, README skipped, guardrail and citation-parsing fixes
- [x] H4 evaluation harness (48 questions) run on NGW — `results/rag_eval_20261209T0418Z/` (auto: correct behaviour 83% RAG vs 56% no-RAG)
- [x] Provisional (not blind) grading by Claude — `grading_sheet_grader2_claude.csv`: correct 1.65 vs 0.83 (p < 0.001), faithful 1.85 vs 1.52 (p = 0.025)
- [x] Hybrid retrieval (BM25 keyword + embeddings, RRF) in `src/llm/rag.py` + `src/llm/keyword_search.py`; old behaviour via `RAG_RETRIEVAL=dense`
- [x] 16 held-out questions (`data/eval/rag_eval_questions_heldout.jsonl`), retrieval check script (`scripts/eval_retrieval.py`), two-grader agreement (`score --second`)
- [x] `.gitignore` fix (`models/` was hiding `src/models/`); 3 commits on branch `real-data-and-leakage-fixes`
- [x] Final report drafted as a Claude Doc (Network Forensics report structure)
- [x] **Live tool + dashboard redesign (2026-12-11)** — weather-style Outlook home page (seasonal outlook from today, live rainfall/temperature/ENSO/IOD vs normal, river flow when connected), light theme with top navigation, demo pages under "Demos"; `src/pipeline/update_live.py`, `src/pipeline/ingest_glofas.py`, `src/models/live_service.py`, `/api/live/outlook`; `ngw_server.sh update` / `schedule`.
- [x] **Branches merged into `main` (2026-12-11)** — groupmate's "dataset updates" kept (district open-data pipeline, Methods page, `/api/kpis`, `/api/boundaries`, `/api/text-signals`, weighted TF-IDF retrieval as `RAG_RETRIEVAL=weighted`); GitHub Actions runs tests + dashboard build on every push.
- [x] **Extended benchmark (2026-12-11)** — `scripts/benchmark_extended.py` → `results/benchmark_extended_20261211T0720Z/`: ETS, Prophet, LSTM added on the same folds, plus 80% interval coverage, Winkler score and CRPS. See A.6.
- [x] **Chatbot upgrades (2026-12-11)** — cross-encoder reranker (`src/llm/rerank.py`, off by default, `--rerank`), forecast-grounded answers (`src/llm/forecast_context.py`), guardrails now refuse personal dosing/diagnosis/investment questions phrased without keywords, 104-question set `data/eval/rag_eval_questions_v2.jsonl` (paraphrases, forecast, new findings, more abstain/refuse), blind AI grader `scripts/grade_with_llm.py`, `score --sheet`.
- [x] **WHO national data checked (2026-12-11)** — WHO GHO has Bangladesh cholera counts only to 2000, so it cannot validate 2000–2021; recorded in findings.
- [x] **Train vs test accuracy (2026-12-11)** — `scripts/train_test_metrics.py` → `results/train_test_20261211T0344Z/`. See A.5.
- [x] **Retrieval comparison (2026-12-11)** — `results/retrieval_eval_20261211T0227Z/`, `results/rag_eval_20261211T0227Z/` (hybrid), `results/rag_eval_20261211T0311Z/` (dense). See A.4.

### A.3 To-do

**Live data and river flow**
- [ ] On the server after deploying: `bash scripts/ngw_server.sh update`, then `bash scripts/ngw_server.sh schedule` (daily refresh)
- [ ] River flow: free account at ewds.climate.copernicus.eu → API key → `CDS_API_KEY=...` in the server's `.env` → `bash scripts/ngw_server.sh update` (first download takes a while)

**Deploy on NGW** (scripts added 2026-12-11)
- [x] ~~Deployed 2026-12-11~~ (`~/CholeraWatch` on ngw, API + dashboard on 127.0.0.1:8000, 104 tests pass there). Redeploy after changes: commit, then `.\scripts\deploy_ngw.ps1`. Was: on your PC: `.\scripts\deploy_ngw.ps1` (builds the dashboard, copies code + `data/raw` + `dist` to `~/CholeraWatch` on ngw, runs setup there)
- [x] Start: `ssh ngw "cd ~/CholeraWatch && bash scripts/ngw_server.sh start"`; open the tunnel (`.\scripts\ngw-tunnel.ps1`) and browse to http://localhost:8000
- [x] ~~Chatbot evaluation on the server~~ — done 2026-12-11, see A.7. Chatbot evaluation on the server (no tunnel needed): `ssh ngw "cd ~/CholeraWatch && bash scripts/ngw_server.sh eval"`; check with `... ngw_server.sh evallog`; copy results back with `scp -r ngw:~/CholeraWatch/results/rag_eval_* results/`

**Runs on your PC**
- [x] ~~Rebuild index, retrieval check, held-out runs (hybrid and dense)~~ — done 2026-12-11
- [x] ~~Chatbot v2 evaluation~~ — run on the server instead (A.7). Was: (about 1–2 hours in total; tunnel open, `.venv-local` active):
  ```powershell
  python chatbot.py --build-index
  python scripts/evaluate_rag.py run --questions data/eval/rag_eval_questions_v2.jsonl
  python scripts/evaluate_rag.py run --questions data/eval/rag_eval_questions_v2.jsonl --rerank
  python scripts/grade_with_llm.py --dir results/rag_eval_<first stamp>
  python scripts/grade_with_llm.py --dir results/rag_eval_<second stamp>
  python scripts/grade_with_llm.py --dir results/rag_eval_20261209T0418Z
  python scripts/evaluate_rag.py score --dir results/rag_eval_20261209T0418Z --sheet grading_sheet_llm_qwen2.5-14b.csv --second results/rag_eval_20261209T0418Z/grading_sheet_grader2_claude.csv
  ```
  The last line measures agreement between the AI grader and Claude's earlier grades. Blind human grading is dropped (group decision, 2026-12-11); the report states the grading is automatic.
- [ ] Optional: free Copernicus CDS account → put the key in `.env` (`CDS_API_KEY`) so river discharge (GloFAS) can be added
- [ ] Commit and push: `git push -u origin real-data-and-leakage-fixes`, then merge into `main`

**People**
- [x] ~~One group member grades blind~~ — replaced by blind AI grading (above). Was: grades `results/rag_eval_20261209T0418Z/grading_sheet.csv` **blind** (don't open `key.json` or Claude's sheet first), then `python scripts/evaluate_rag.py score --dir results/rag_eval_20261209T0418Z --second results/rag_eval_20261209T0418Z/grading_sheet_grader2_claude.csv`
- [ ] Group agrees the framing (default used in the report: SARIMA benchmark + explanatory lag analysis; H1/H2 reported as not supported)
- [ ] Fill course code/name and confirm group members on the report cover
- [ ] Verify the two hospital coordinates in `src/config.py`
- [ ] Decide on the icddr,b request (`data/data_request_icddr_b_v2.md`); a lecturer's endorsement helps

**Code / writing (Claude can do next)**
- [ ] Add the retrieval comparison (A.4) and blind-grading result to the report
- [ ] Presentation slides from the report, if the course needs them
- [ ] Optional: replace the 3 hand-written chatbot sources with primary documents (e.g. WHO cholera fact sheet)
- [ ] Optional (needs CDS key): GloFAS river discharge as a flood variable, aggregated monthly
- [ ] Optional: rebuild `app/dashboard/dist` (`npm run build`)

### A.4 Retrieval comparison (2026-12-11)

Share of questions whose top-5 retrieved chunks include a passage containing the answer (questions with only very short key facts, e.g. "14" or "1%", excluded because no passage can be matched to them):

| Question set | Dense (old) | Hybrid (new) | BM25 only |
|---|---|---|---|
| Original set (28 measurable) | 79% | **100%** | 100% |
| Held-out set (15 measurable) | 67% | **80%** | 100% |

Hybrid never missed a passage that dense found. End-to-end on the 16 held-out questions (Qwen 2.5, RAG answers): key-fact recall **75% hybrid vs 59% dense**, correct behaviour **81% vs 69%**; hybrid better on 3 questions, worse on 0 (Wilcoxon p = 0.10 — too few questions to be significant). No-RAG recall on the same questions: 12%.

Caveat: evaluation questions were written from the documents, so they share their wording, which favours keyword search; real users paraphrase, which favours embeddings. That is why hybrid (not BM25 alone) stays the default. A possible next step is to weight the keyword ranking more in the fusion — test it on a new question set, not these.

### A.5 Train vs test accuracy (2026-12-11)

SARIMA fitted on 2000–2015, tested one month ahead on 2016–2021 (parameters frozen). Train scores exclude a 13-month warm-up.

| Set | Months | Mean cases | MAE | RMSE | R² | Seasonal-naive MAE |
|---|---|---|---|---|---|---|
| Train (2001-02 – 2015-12) | 179 | 35.5 | 14.3 | 21.5 | 0.50 | 20.3 |
| Test (2016-01 – 2021-12) | 72 | 21.1 | 10.4 | 15.4 | 0.47 | 16.6 |

No overfitting (R² 0.50 → 0.47). On test, SARIMA is 38% below the seasonal baseline and closer in 65% of months (Wilcoxon p = 0.0006). Outbreak accuracy (months > 77.5 cases) looks high — 90.5% train, 97.2% test — but always answering "no" scores 88.8% and 97.2%; recall is 7/20 on train and 0/2 on test. Use MAE/R² as the accuracy measures; report outbreak detection as a limitation. Details: [Model accuracy and data sources](https://claude.ai/artifact/LZV2cmw6LVozKYGiSu4MuE).

### A.6 Extended benchmark (2026-12-11)

Same 66–67 leak-free folds per lead as the main experiment. MAE in cases/month (p vs seasonal naive, paired Wilcoxon):

| Model | 1 month | 2 months | 3 months | 80% coverage (1 m) | CRPS (1 m) |
|---|---|---|---|---|---|
| SARIMA | **14.1** (0.001) | **16.9** (0.053) | 17.5 (0.105) | 72% | **10.4** |
| ETS (Holt-Winters) | 16.3 (0.081) | 19.6 | 20.1 | 64% | 12.0 |
| Prophet | 17.0 (0.44) | 17.0 | **17.3** (0.31) | 62% | 12.4 |
| Seasonal naive | 20.1 | 19.9 | 19.8 | 76% | 14.7 |
| LSTM | 24.2 (worse, 0.038) | 33.2 | 26.5 | — | — |

SARIMA is best or tied at every lead and has the best probabilistic scores; Prophet's 3-month edge over SARIMA is not significant (p = 0.79). The LSTM is significantly worse than even seasonal naive: 264 points are too few for a neural network. All 80% intervals are too narrow (nominal 80%).

### A.7 Chatbot evaluation, 104 questions (2026-12-11, on ngw)

Runs: `results/rag_eval_20261211T0808Z/` (hybrid) and `results/rag_eval_20261211T0832Z/` (hybrid + reranker), both graded blind by Qwen 2.5 (`grading_sheet_llm_qwen2.5-14b.csv`); log in `results/eval_v2_log.txt`.

| | With retrieval | Without |
|---|---|---|
| Correct behaviour | **90%** | 43% |
| Key-fact recall (answerable) | **0.85** | 0.24 |
| Graded correctness (0–2) | **1.78** | 1.09 (p < 0.001) |
| Graded faithfulness (0–2) | **1.83** | 1.56 (p < 0.001) |
| Answers with an invented fact | 1 | 7 |

- Forecast questions answered correctly 83% (0% without retrieval); paper questions weakest (correctness 1.50 vs 0.80, p = 0.09).
- Reranker: no overall gain (recall 0.87 vs 0.85, p = 0.51; correctness p = 0.79); helps paper/findings, hurts paraphrases → stays off by default.
- AI grader vs Claude's earlier grades (48 old answers): correctness κ = 0.78 (substantial), faithfulness κ = 0.48 (moderate). Same model wrote and graded the answers: stated as a limitation.

---

## B. Environment & infrastructure

- **Local Workspace (Windows):** `C:\Users\ASUS\Documents\Programming\CholeraWatch`
- **Remote Training Server (NGW GPU Server):**
  - **SSH endpoint:** `ssh -p 225 feri@i.pt-ngw.com` (the interactive shell reports hostname `edgexpert-289d`; verified reachable from this session using the configured key on 2026-11-30).
  - **Hardware (per prior handoff):** 20 CPU cores, 121 GiB RAM, 1.7 TB free NVMe, NVIDIA GB10 GPU (not independently re-checked in this session).
  - **Project Path (verified 2026-11-30):** `/home/binus/lecturers/feri/CholeraWatch` (`~/CholeraWatch`), not `~/ChoLeRa`.
  - **Python Environment (verified):** `~/CholeraWatch/.venv` (Python 3.12).

---

### Completed before 2026-12-08 (original setup)

### Project Setup & Environment
- [x] Project structure, `pyproject.toml` (fixed `build-backend = "setuptools.build_meta"`), `.env.example`, and `src/config.py`
- [x] Planning & documentation: `plan.md`, `Proposal.md`, `MODELS_TRAINING_GUIDE.md`
- [x] Data-sharing request templates: `data/data_request_dghs_iedcr.md`, `data/data_request_icddr_b.md`
- [x] NGW GPU server provisioned; remote checkout at `~/CholeraWatch`, `.venv` installed, and `.env` exists on server (verified 2026-11-30). Never copy secret values into this checklist.
- [x] Test suite verified locally (`pytest -q` — 15 passed; prior record) and on the remote checkout (`.venv/bin/python -m pytest -q` — 15 passed, 2026-11-30).
- [x] Confirmed SSH key authentication from this session to `i.pt-ngw.com:225`; remote `hostname` is `edgexpert-289d`, account `feri` (2026-11-30).
- [x] Checked remote `.env` key presence without displaying values (2026-11-30): `CDS_API_KEY`, `EARTHDATA_USERNAME`, `EARTHDATA_PASSWORD`, `GEE_SERVICE_ACCOUNT`, and `GEE_KEY_FILE` are empty. No credential values were read or copied.

### Data Pipeline & Feature Engineering
- [x] Ingestion scripts implemented (`src/pipeline/ingest_*.py`: health, climate, flood, population, WASH, World Bank, text)
- [x] Cleaning & merging pipeline (`src/pipeline/clean.py`)
- [x] Synthetic benchmark generator (`src/pipeline/generate_synthetic_benchmark.py`) and dataset (`data/processed/merged_panel.csv`, 16,705 rows)
- [x] Feature engineering (`src/features/build_features.py` -> `build_feature_matrix(df)`)

### ML Modeling & Evaluation
- [x] Baseline models (`src/models/baseline.py` — Seasonal Naïve, SARIMA, Prophet)
- [x] ML training (`src/models/train.py` — `run_cv_pipeline`, XGBoost, Random Forest, rolling-origin CV)
- [x] Evaluation & ablation (`src/models/evaluate.py` — MAE, RMSE, F1, PR-AUC, TreeSHAP, `run_ablation`)
- [x] Benchmark CV training & ablation executed on NGW server; saved `models/xgboost_4w.pkl` and `models/rf_4w.pkl` (alongside `models/rf_benchmark_test.pkl`)

### LLM, RAG & NLP
- [x] Zero-shot entailment classifier (`zero_shot.py` using `BART-Large-MNLI`)
- [x] RAG pipeline, explainer, and guardrails (`src/llm/rag.py`, `explainer.py`, `guardrails.py`, `chatbot.py`)
- [x] Curated RAG documents in `sources/` (`who_cholera_factsheet.md`, `bangladesh_cholera_epidemiology.md`, `worldbank_river_project.md`)
- [x] Ollama `qwen2.5:14b` pulled, ChromaDB vector store built (`python chatbot.py --build-index`), and RAG Q&A verified end-to-end

### Web App (Backend & Frontend)
- [x] FastAPI backend (`app/api/main.py`) with `/health`, `/api/districts`, `/api/history`, `/api/forecast`, `/api/explain`, `/api/chat`, `/api/worldbank`
- [x] React + Vite dashboard (`app/dashboard/` + built `dist/`) with 8 pages: `Overview`, `RiskMap`, `Trends`, `Drivers`, `ScenarioTool`, `InvestmentOverlay`, `OutbreakSignals`, `Chat`

---

## C. Strategic decision (2026-11-30)

**Data route: two-site study.** The district-week outcome target is not obtainable in a predictable timeframe. The study now targets **icddr,b hospital monthly confirmed cholera counts for Dhaka and Matlab (2000–2021)** with CHIRPS/ERA5 climate at those two sites. Rationale: it is real, published-supported surveillance data, the proposal explicitly anticipates coarse/varied granularity, and the lag-analysis questions (RQ1, H1, H3) remain answerable. The 64-district map becomes a stretch goal, not a deliverable.

**Execution order: app first.** The API/dashboard are being made honest and model-backed before the empirical work resumes, so no demo logic gets mistaken for results.

---

### Note on the original plan (superseded)

The original sections "Known Gaps & Placeholders" and "Remaining To-Do Checklist (Phases A–D)" described the 64-district weekly design. They are resolved or replaced as follows:

| Original item | Outcome |
|---|---|
| Real district-week surveillance, boundaries, `clean.py` rebuild | Replaced by the monthly icddr,b series (`src/pipeline/two_site.py`); district map kept as a labelled demo |
| ERA5/CDS climate ingest | Replaced by NASA POWER (no key); ERA5/GloFAS optional (CDS key still empty) |
| WHO DON / ReliefWeb text, `zero_shot.py` signals | Not pursued (0 results / HTTP 403); Outbreak Signals page labelled demo |
| Phase B: retrain models, evaluate, export charts | Done on real data (`results/two_site_*`, `results/lag_analysis_*`, `paper/figures/`) |
| Phase C: `/api/forecast` placeholders, hardcoded KPIs | Done; real data via `/api/monthly/*`; `/api/worldbank` still empty (World Bank returned no projects) |
| Phase D: RAG sources, 40–60 question evaluation, paper | Done / in progress (see A.3); notebooks not created (scripts used instead) |
| Server models `xgboost_4w.pkl`, `rf_4w.pkl` | Trained with leaky code on synthetic data — do not quote |

---

## D. Dated log (kept for reference)

### Progress update (2026-12-08): leakage fixes + two-site pipeline

- [x] **Label leakage fixed in CV:** `rolling_origin_splits(..., gap_weeks=lead)` drops `lead` periods between train and test, so no training label falls inside the test window. Test windows are now exactly `test_weeks` long (were one period too long). `run_cv_pipeline` and `run_ablation` apply the gap automatically.
- [x] **Look-ahead features fixed:** `discharge_anomaly`, `flood_flag` (p90) and `temp_anomaly` now use expanding PAST-only statistics per group (min 12 periods), not the full series.
- [x] **Outbreak threshold** in `outbreak_metrics` now comes from training targets (`y_train=`); F1/PR-AUC are computed per fold in `run_cv_pipeline`.
- [x] Ablation "no_flood" now also drops `flood_sanitation_risk_interaction`; scenarios with no matching features are skipped.
- [x] **Two-site monthly pipeline:** `src/pipeline/two_site.py` (loader + validation for Das et al. 2023 Supp. Table 3, COVID flag, synthetic stand-in for testing), `build_feature_matrix(group_col="site", ...)` monthly mode, `scripts/run_two_site.py` (baselines, XGBoost-Poisson, RF, ablation, saved results under `results/`). Input template: `data/icddrb_monthly_TEMPLATE.csv`.
- [x] **Keyless climate:** `python -m src.pipeline.ingest_climate_power` → `data/raw/climate_power_monthly.csv` (NASA POWER monthly precip/T2M/RH2M at the two sites). Site coordinates in `src/config.py` (`STUDY_SITES`) are approximate — verify.
- [x] Tests: **40 passed** (16 new in `tests/test_leakage.py`, `tests/test_two_site.py`).
- (tracked above) Obtain Supplementary Table 3 (Supplementary Information file of Das et al. 2023, not the article PDF) and save as `data/raw/icddrb_monthly_cholera.csv`.
- (tracked above) Run climate ingest + `python scripts/run_two_site.py --cases ... --climate ...` on real data.
- (tracked above) Existing weekly models (`xgboost_4w.pkl`, `rf_4w.pkl`) were trained with the leaky CV/features; retrain before quoting any metric.

### First real-data run (2026-12-08)

- [x] Supplementary Table 3 extracted from the Das et al. (2023) Supplementary Information (.docx) → `data/raw/icddrb_monthly_cholera.csv`. **It is ONE combined series ("Dhaka and Matlab Hospital"), not split by site**; total 8,222 ≈ Dhaka's 8,221. Loaded as site `combined`. Two cells derived (flagged in the `derived` column): Jan 2011 = 3 (source cell reads "this"; fixed by the 2011 year total), and year 2000 = Overall column minus 2001–2021 (341 cases; source table omits 2000). All row/column totals reconcile to 8,222.
- [x] NASA POWER monthly climate at Dhaka coordinates → `data/raw/climate_power_monthly.csv` (fetched via browser; checksums verified).
- [x] First run: `results/two_site_20261208T0611Z/`. XGBoost has the lowest mean MAE at every lead (17.1 / 19.1 / 18.7 cases vs seasonal naive 20.1 / 19.9 / 19.8), but paired fold tests are **not significant** (Wilcoxon p = 0.34–0.87), and climate features do **not** significantly improve MAE (p = 0.14–0.57). Outbreak F1 is near zero because cases halved after 2010 (40.4 → 21.9/month), so few test months exceed the training-era 90th percentile.
- (tracked above) Next: handle the post-2010 level shift (log/ratio target or trend term), add ENSO/IOD indices and river discharge, add SARIMA baseline, re-run. Per-site data still needs the icddr,b request.

### Second real-data run (2026-12-08, afternoon) — `results/two_site_20261208T0740Z/`

- [x] Added ENSO (NOAA PSL Niño 3.4 anomaly) and IOD (HadISST DMI) monthly indices, 1998–2021 → `data/raw/climate_indices_monthly.csv` (checksums verified); lagged 1–7 months (`add_index_lags`).
- [x] Added level-relative target option (`run_cv_pipeline(level_col="level_12m")`): models predict change vs. the trailing 12-month mean known at forecast time, to follow the post-2010 drop without a hand-picked breakpoint.
- [x] Added leak-free SARIMA(1,0,1)(1,0,1)12 on log counts (`baseline.sarima_origin_forecasts`), re-filtered at each forecast origin.
- [x] Runner now compares all models on identical folds with paired Wilcoxon tests (`p_vs_seasonal_naive`, `p_vs_best`). Tests: **43 passed**.
- **Findings (MAE, cases/month; mean month = 31 cases):**
  - **SARIMA is the best model** at all leads: 14.1 / 16.9 / 17.5 vs seasonal naive 20.1 / 19.9 / 19.8. It significantly beats seasonal naive at 1 month (p = 0.001, wins 67% of folds), borderline at 2 months (p = 0.053), not at 3 (p = 0.11). It also beats the best XGBoost at 1 month (p < 0.001) and 2 months (p = 0.035).
  - **No ML configuration significantly beats seasonal naive** (all p ≥ 0.13). Best ML: XGBoost with local climate (16.6 / 18.6 / 18.4) and RF with indices + level target (17.1 / 17.7 / 17.9).
  - **ENSO/IOD indices made XGBoost worse** (likely overfitting: 14 extra features on ~250 months).
  - **Local climate (rainfall/temp/humidity) adds no significant forecast skill** (removing it: p = 0.49–0.67). H1 is not supported *as a forecasting claim* on this pooled monthly series.
  - Implication for the paper: on 264 pooled monthly counts, a classical seasonal model outperforms tree ML; H2 (ML > classical) is not supported here. This is a reportable result, not a failure.
- (tracked above) Next: SARIMAX with lagged rainfall/ENSO as exogenous inputs (tests H1 inside the best model); an explanatory lag analysis (negative binomial distributed-lag model) for RQ1; river discharge (GloFAS, needs CDS key).
- (tracked above) **Decision needed (project group):** how to frame H1/H2 given these results, and whether to wait for per-site/weekly data from icddr,b.

### Third run (2026-12-08, evening): climate in the best model, lag analysis, figures

- [x] **SARIMAX** (`scripts/analyze_lags.py`, part A; `results/lag_analysis_20261208T1045Z/sarimax_vs_sarima.csv`): adding rainfall (lagged ≥ lead) to SARIMA changes MAE by < 0.4 cases/month, not significant (p = 0.57–0.89). Adding ENSO/IOD makes it significantly **worse** at 1 and 3 months (p = 0.011, 0.003). → Climate does not improve forecasts of this series.
- [x] **Negative binomial lag analysis** (part B; `nb_lag_rate_ratios.csv`): one exposure-lag per model, adjusted for month-of-year, smooth time trend and COVID, HAC SEs, Benjamini–Hochberg correction. **No association is significant after correction (all p_BH ≥ 0.45).** Largest effects: temperature at lag 3 (RR 1.62 per SD, 95% CI 0.98–2.68, raw p = 0.059) and ENSO at lag 5 (RR 0.91, 0.81–1.02, raw p = 0.099). Interpretation: the strong seasonal cycle (Fig. 2) is climate-linked, but **year-to-year climate anomalies** do not explain additional variation in this pooled monthly series.
- [x] **Figures** (`scripts/make_figures.py` → `paper/figures/`): fig1 monthly series, fig2 seasonality vs rainfall, fig3 model comparison, fig4 lag rate ratios. Re-run the script after any new results.
- [x] **icddr,b request redrafted** → `data/data_request_icddr_b_v2.md` (addressed to Ms. Armana Ahmed; asks for per-site monthly counts + patient denominators, 2000–2021). Placeholders to fill: date, university, course, emails (course lecturer optional).
- [x] Tests: **44 passed**.

#### TO-DO (people, not code)
- (tracked above) **Group meeting** (no supervisor; group project): agree the report's framing given the results (seasonal SARIMA beats ML; no significant climate-anomaly effect on pooled monthly data). Suggested framing: rigorous negative/benchmark result + explanatory lag analysis; per-site data as the planned extension.
- (tracked above) **Send the icddr,b request** (fill placeholders; optional course-lecturer endorsement; send from university email).
- (tracked above) **Commit and push** all work since 2026-12-08 (code, tests, results, figures). Note `data/raw/` and `models/` are git-ignored by design.
- (tracked above) Verify the two hospital coordinates in `src/config.py` (`STUDY_SITES`).
- (tracked above) Decide whether to keep the 64-district map in the dashboard (synthetic data) or switch the dashboard to the real monthly series.
- (tracked above) Optional: CDS key for ERA5/GloFAS (river discharge as the flood variable).

### Dashboard on real data (2026-12-08, night)

- [x] **API**: new `/api/monthly/history`, `/api/monthly/forecast?months=3`, `/api/monthly/findings` (`src/models/monthly_service.py`). SARIMA forecast with 90% interval and a risk level relative to the same calendar month in 2011–2021. Backtest: parameters fitted to Dec 2015 only, then 1-month-ahead forecasts for 2016–2021 → **MAE 10.4 vs 16.6 for seasonal naive (38% lower)**. Old district endpoints unchanged.
- [x] **Dashboard**: Overview, Trends and Evidence pages now show only real data computed from the API and results files. Removed invented content: fake "advisory bulletins" (Overview), simulated seasonal arrays and an unsupported "3–6 week lag" claim (Trends), fabricated SHAP rankings and a fabricated "24.6% MAE increase" (Drivers → now "Evidence"). Risk Map, What-If, World Bank and Outbreak Signals carry a "Demo — not real surveillance data" banner.
- [x] Fixed: the top bar always showed "FastAPI: Offline" because the Vite proxy did not forward `/health`.
- [x] Screenshots for the report → `paper/screenshots/`. Tests: **49 passed**; dashboard builds (`npm run build`).
- [x] Git: all work committed on branch `real-data-and-leakage-fixes`. Also fixed `.gitignore` (`models/` was hiding `src/models/`, so the model code had never been on GitHub).
- (tracked above) **Push** from your own terminal: `git push -u origin real-data-and-leakage-fixes`, then merge into `main` on GitHub.
- (tracked above) Rebuild `app/dashboard/dist` (`npm run build`) if you serve the built version.

### Chatbot (RAG) knowledge and H4 evaluation (2026-12-08, late)

- [x] **New sources:** `sources/cholerawatch_findings.md` (generated from data + results by `scripts/build_findings_source.py`; re-run after new results) and the full Das et al. 2023 paper (`sources/das2023_vibrio_cholerae_bangladesh_2000_2021.pdf`, CC BY 4.0).
- [x] **Loader fixes** (`src/llm/rag.py`): PDFs were silently skipped (PyPDF2 not installed) → now read with `pypdf` (added to `pyproject.toml`); `sources/README.md` was indexed and cited as a source → now skipped.
- [x] **Guardrail fixes** (`src/llm/guardrails.py`): any question containing "vaccine" was refused (blocking public-health facts such as oral-vaccine efficacy); substring matching meant "livestock" tripped "stock" and "personal hygiene" tripped "personal". Now whole-word matching and personal-advice phrases only.
- [x] **Corpus correction:** `bangladesh_cholera_epidemiology.md` claimed a 3–6 week lag was "identified by … TreeSHAP" (the project never produced this). Attribution removed and a note added that the project's monthly data did not reproduce the lag.
- [x] **H4 evaluation harness:** 48 questions in `data/eval/rag_eval_questions.jsonl` (12 corpus, 12 project findings, 10 from Das 2023, 7 unanswerable, 7 refusal), each with reference answer and key facts. `scripts/evaluate_rag.py run` asks each question with and without retrieval; writes auto metrics and a **blinded** grading sheet; `score` unblinds and runs paired Wilcoxon tests. Tests: **61 passed**.
- (tracked above) **On your machine:** `pip install -e ".[dev]"` (adds pypdf) → tunnel to NGW (`.\scripts\ngw-tunnel.ps1`) → `python chatbot.py --build-index` → `python scripts/evaluate_rag.py run` (~96 Qwen calls) → group grades `grading_sheet.csv` (2 people independently, then agree) → `python scripts/evaluate_rag.py score --dir results/rag_eval_<time>`.
- (tracked above) Optional: replace the three hand-written summaries in `sources/` (WHO, epidemiology, World Bank) with the real documents (e.g. the WHO cholera fact sheet text), since their figures are not cited to primary sources.
