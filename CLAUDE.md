# CholeraWatch — agent context

ML forecasting of flood-driven cholera risk in Bangladesh (satellite + surveillance), FastAPI backend, React dashboard, Qwen RAG chatbot.

## Layout

- `src/pipeline`, `src/features`, `src/models` — core ML
- `src/llm` — RAG + Ollama
- `app/api` — FastAPI (`uvicorn app.api.main:app`)
- `app/dashboard` — Vite/React
- `data/raw`, `data/processed` — gitignored bulk data
- `sources/` — RAG corpus
- `paper/`, `PaperNProposal/` — documents

## Commands

```bash
pip install -e ".[dev]"
pytest tests/
uvicorn app.api.main:app --reload --port 8000
cd app/dashboard && npm install && npm run dev
ollama pull qwen2.5:14b
```

## Conventions

- Python 3.10+, type hints on public APIs
- No secrets in repo; use `.env` from `.env.example`
- District-level joins must match surveillance geography keys
- Avoid label leakage in temporal splits

## Remote

`origin` → `https://github.com/Krozlov/CholeraWatch.git`
