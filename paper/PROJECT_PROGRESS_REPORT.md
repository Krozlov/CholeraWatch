# CholeraWatch Project Progress Report

**Status date:** 2026-11-30 (updated after NGW verification)
**Project:** *CholeraWatch: Machine Learning Forecasting of Flood-Driven Cholera Risk in Bangladesh, with an LLM Decision-Support Layer*  
**Proposal reviewed:** `PaperNProposal/CholeraWatch Project Proposal.docx`  
**Status tracker:** `PROJECT_CHECKLIST.md`

## Executive summary

The project has a working research prototype: ingestion/cleaning and feature-engineering code, synthetic benchmark data, baseline and tree-based forecasting pipelines, an evidence-grounded RAG chatbot, and a multi-page dashboard. However, the central research objective—validated district-level cholera/AWD forecasts using real observations—has **not yet been achieved**. The current benchmark is synthetic, the public-source checks so far do not provide weekly district surveillance, the boundary file is missing, and recent attempts could not retrieve outbreak text from ReliefWeb/WHO DON.

The appropriate next milestone is to secure suitable real health data and administrative boundaries, then establish a reproducible real-data pipeline. The NGW training server is now accessible over SSH from this Claude Code session; its remote checkout and Python environment were verified, and the remote test suite passes. On 2026-11-30, the remote `.env` was checked without exposing secret values: CDS, Earthdata and GEE entries were all empty. Until the data gap is resolved, model outputs and UI forecasts must be labelled synthetic/demo and must not be presented as operational public-health forecasts.

## Progress by workstream

| Workstream | Current state | Assessment |
|---|---|---|
| Project foundation | Python project structure, configuration, planning documents, request templates and tests are recorded as complete in the checklist (15 tests previously passed). | Prototype foundation in place; rerun tests before the next release. |
| Data engineering | Source-specific ingesters, cleaning pipeline and feature builder exist. Synthetic panel has 16,705 rows. | Code exists, but the real district-week panel is not assembled. |
| Public-data checks (2026-11-30) | World Bank API outputs were saved on NGW: 2 documents, 79 indicator observations, and no matching project records for the query. WHO GHO returned annual country-level records (1974–2025, with many missing/zero values). WHO Disease Outbreak News returned no matches. ReliefWeb returned HTTP 403 on both local and NGW attempts. | Useful exploratory pulls, but not the target weekly district-level outcome dataset. Raw outputs are git-ignored and not included in version control. |
| Other data | Remote `data/raw/` has 5 schema-checked files from the public pulls; `data/boundaries/` contains only its README. Server `.env` exists, but CDS, Earthdata, and GEE entries were found empty (checked without exposing values). Local `.env` is absent. Population ingester's default writes a hardcoded/sample-like summary for 12 districts. | No verified live district population layer or boundary layer yet. Climate/flood/WASH ingesters need source/credential setup and review. |
| Forecasting | Seasonal naïve/SARIMA/Prophet baselines, XGBoost/RF rolling CV, evaluation and ablation code exist. Benchmark models were previously trained on the NGW server. | Existing model artifacts/metrics are benchmark artifacts, not evidence of real-data performance. Production horizons and evaluations remain pending. |
| RAG and text classification | RAG/explainer/guardrail/chatbot code and a small curated corpus exist; local Ollama and index were previously verified. Zero-shot BART classifier exists. | Needs broader sources and an evaluation set. No useful news/outbreak text was pulled in the latest ingestion attempt. |
| Dashboard/API | FastAPI endpoints and eight React/Vite pages exist. | Checklist identifies placeholder forecast/explanation/World Bank API logic, static Overview KPIs, and a simulated grid instead of a real choropleth. |
| Research/paper | Proposal contains research questions, hypotheses, methods, limitations, ethics, references and an IMRaD mapping. | A results paper cannot be completed responsibly until real-data experiments and RAG evaluation are run. |
| Remote compute | SSH key authentication now works from this Claude Code session to `i.pt-ngw.com:225`; hostname `edgexpert-289d`, account `feri`, checkout `~/CholeraWatch`, Python 3.12 venv. Remote `pytest -q`: **15 passed**. Benchmark artifacts present: XGBoost 4-week and RF 4-week / test models. | Access is confirmed. Existing model files are benchmark artifacts, not validation on real surveillance data. |

## Research plan and readiness

The proposal's core questions remain coherent: (1) climate/flood drivers and lags, (2) forecasting skill at 1-, 2- and 4-week horizons against seasonal baselines, (3) whether RAG reduces unsupported explanations, and (4) overlap between predicted risk and flood/WASH investments. Its methodological safeguards—rolling-origin validation, MAE/RMSE and outbreak metrics, ablation, SHAP/lag analysis, explicit outcome limitations, and decision-support framing—should be retained.

A key dependency is the outcome dataset. Annual national WHO GHO values cannot support the proposed district-week forecast or validate hypotheses about multi-week lags. The proposal explicitly permits a clearly labelled semi-synthetic fallback for demonstrating the pipeline, but those results must not be described as real surveillance evidence.

## Recommended next actions (in order)

1. **Keep the server connection stable and protect credentials:** SSH key authentication from this Claude Code session is confirmed. The server checkout is `/home/binus/lecturers/feri/CholeraWatch`; its Python 3.12 virtual environment is `.venv`. Checked credential entries for CDS, Earthdata, and GEE are empty. Never put passwords or key material in chat, reports, or project files.
2. **Resolve the health-data plan:** pursue the documented DGHS/IEDCR/icddr,b/BBS requests and determine whether hospital-based monthly counts can be obtained. Record target definition (confirmed cholera vs. AWD), spatial unit, temporal frequency, dates, and data-use permission before modeling.
3. **Obtain boundary data:** select a reputable Bangladesh ADM2 source, verify district names/count and license, then place the GeoJSON in `data/boundaries/` and test map joins.
4. **Audit and run data sources:** review each ingester's actual implementation and output before treating it as live data. Specifically, do not rely on the 12-district population sample as observed WorldPop data; investigate ReliefWeb 403; broaden/check World Bank query; obtain and validate climate/flood data and credentials as available.
5. **Build and validate the real panel:** harmonize names and time keys, document missingness and provenance, and ensure health, climate and district-boundary coverage align before running cleaning/feature engineering.
6. **Train/evaluate only after data validation:** run baselines and 1/2/4-week rolling-origin experiments, ablation and uncertainty/SHAP analyses; save metrics and figures with dataset provenance and explicit limitations.
7. **Then wire production app behavior:** replace placeholders with model-backed forecast/explanation and verified source outputs; render the real GeoJSON; visibly label stale or demo data.
8. **Complete RAG evaluation and paper:** expand licensed sources, create the proposal's 40–60-question evaluation, compare RAG vs. no-RAG faithfulness, and write Results/Discussion only from reproducible outputs.

## Current decision

Do not start production-model retraining or claim real district-level forecasting performance yet. NGW access and the server test suite are confirmed, but the immediate blocker remains verified, appropriately granular health outcome data, followed by district boundaries and usable outbreak-text sources. Continue prototype work only with synthetic/demo labelling until those prerequisites are satisfied.

## Related project documents

- Proposal: `PaperNProposal/CholeraWatch Project Proposal.docx`
- Checklist/status handoff: `PROJECT_CHECKLIST.md`
- Technical plan: `plan.md`
- Model guide: `MODELS_TRAINING_GUIDE.md`
