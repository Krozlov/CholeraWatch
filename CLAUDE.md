# CholeraWatch: agent context

Weekly cholera forecasting and early warning for icddr,b Dhaka Hospital (1996-2024 weekly series), FastAPI backend, React dashboard, Qwen RAG chatbot.

## Layout

- `01_..08_*.py`, `run_all.py`, `config.py`: forecasting pipeline
- `cholerawatch/`: model code (`io`, `features`, `models`, `metrics`, `backtest`), `service.py`, `live.py`, `district.py`
- `cholerawatch/llm/`: RAG, guardrails, forecast and live grounding (Ollama)
- `app/api`: FastAPI (`uvicorn app.api.main:app`)
- `app/dashboard`: Vite/React
- `data/raw`: source data (committed); `data/interim`, `data/processed`, `models`: re-created by the pipeline
- `results/`: pipeline outputs (committed)
- `sources/`: RAG corpus
- `PaperNProposal/`: proposal

## Commands

```bash
pip install -r requirements.txt
python run_all.py
pytest -q
uvicorn app.api.main:app --reload --port 8000
cd app/dashboard && npm install && npm run dev
python scripts/build_findings_source.py && python chatbot.py --build-index
ollama pull qwen2.5:14b
```

## Conventions

- Python 3.10+, type hints on public APIs
- One-line `#` comments only, no docstrings or multi-line comments; no em dashes
- No secrets in repo; use `.env` from `.env.example`
- Avoid label leakage in temporal splits: features and thresholds use past data only
- Console output of pipeline steps: one `-----` line per section

## Remote

`origin` -> `https://github.com/Krozlov/CholeraWatch.git`
