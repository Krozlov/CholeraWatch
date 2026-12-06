# CholeraWatch — Local Startup Guide (Windows)

Project root:

```text
C:\Users\ASUS\Documents\Programming\CholeraWatch
```

All commands below assume you start from this folder unless noted.

---

## Prerequisites

| Item | Notes |
|------|--------|
| Python venv | `.venv-local` in the project root (create once: `python -m venv .venv-local` then `pip install -e ".[dev]"`) |
| Node.js | For the React dashboard |
| SSH host `ngw` | `~/.ssh/config` → `Host ngw`, `HostName i.pt-ngw.com`, `User feri`, `Port 225` |
| `.env` | Copy from `.env.example`; needs `OLLAMA_HOST=http://localhost:11434` |

Qwen runs on the **NGW GPU server**, not on your PC. You must forward Ollama (port **11434**) before `/api/chat` and `/api/explain` work.

---

## Quick start (three terminals)

### Terminal 1 — SSH tunnel (keep open)

From the project root:

```bash
cd C:\Users\ASUS\Documents\Programming\CholeraWatch
```

**Git Bash / WSL:**

```bash
./scripts/ngw-tunnel.sh
```

**PowerShell:**

```powershell
powershell -ExecutionPolicy Bypass -File scripts/ngw-tunnel.ps1
```

**Manual equivalent:**

```bash
ssh -N -L 11434:127.0.0.1:11434 -L 8000:127.0.0.1:8000 -L 5173:127.0.0.1:5173 ngw
```

Verify Ollama:

```bash
curl http://localhost:11434/api/tags
```

You should see `qwen2.5:14b` in the JSON.

---

### Terminal 2 — FastAPI backend

From the project root:

```bash
cd C:\Users\ASUS\Documents\Programming\CholeraWatch
.\.venv-local\Scripts\uvicorn.exe app.api.main:app --reload --port 8000
```

Check:

- Browser or curl: `http://localhost:8000/health`  
  Look for `"ollama": "ok"` when the tunnel is up.

---

### Terminal 3 — React dashboard

From the project root, then into the dashboard:

```bash
cd C:\Users\ASUS\Documents\Programming\CholeraWatch
cd app\dashboard
npm install
npm run dev
```

Open the UI (default): **http://localhost:5173**

The Vite dev server proxies `/api` to `http://localhost:8000`, so Terminal 2 must be running.

---

## Folder map (what you are starting)

```text
CholeraWatch\                    ← project root (Terminals 1 & 2)
├── .venv-local\                 ← Python (uvicorn, pytest, chatbot)
├── .env                         ← OLLAMA_HOST, API port, etc.
├── app\
│   ├── api\main.py              ← FastAPI (uvicorn target)
│   └── dashboard\               ← Terminal 3: npm run dev here
├── chroma_db\                   ← RAG index (copy from NGW or rebuild)
├── scripts\
│   ├── ngw-tunnel.sh
│   └── ngw-tunnel.ps1
└── src\llm\                     ← Qwen via OLLAMA_HOST
```

---

## Optional: RAG chatbot (CLI)

From the project root, with the tunnel running:

```bash
cd C:\Users\ASUS\Documents\Programming\CholeraWatch
.\.venv-local\Scripts\python.exe chatbot.py
```

Rebuild the vector index if `chroma_db/` is missing:

```bash
.\.venv-local\Scripts\python.exe chatbot.py --build-index
```

Or copy from NGW:

```bash
scp -r ngw:~/CholeraWatch/chroma_db .
```

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Chat / explain fails; connection refused on 11434 | Start Terminal 1 (`ngw-tunnel`) and verify `curl http://localhost:11434/api/tags` |
| `/health` shows `"ollama": "unreachable"` | Same as above |
| Dashboard loads but API errors | Start Terminal 2 (uvicorn on 8000) |
| `ModuleNotFoundError: chromadb` | `.\.venv-local\Scripts\pip.exe install -e .` or `pip install chromadb sentence-transformers` |
| After reboot | Re-run the SSH tunnel (it does not persist) |

---

## Running the app on NGW instead (optional)

If uvicorn and `npm run dev` run **on the server**, use the tunnel for ports 8000 and 5173 only, or browse via forwarded ports. Ollama still lives on the server at `127.0.0.1:11434` there; locally you still forward **11434** when the API runs on Windows.

---

## One-line reminder

```text
Tunnel (ngw) → uvicorn from project root → npm run dev in app\dashboard
```
