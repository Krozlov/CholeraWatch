#!/usr/bin/env bash
# CholeraWatch on the NGW server. Run from the project folder on the server:
#
#   bash scripts/ngw_server.sh setup    # Python env, dependencies, chatbot index, tests
#   bash scripts/ngw_server.sh start    # API + dashboard on 127.0.0.1:8000 (background)
#   bash scripts/ngw_server.sh status   # is it running? health check
#   bash scripts/ngw_server.sh stop
#   bash scripts/ngw_server.sh restart  # stop + start; run this after every deploy
#   bash scripts/ngw_server.sh logs     # follow the API log
#   bash scripts/ngw_server.sh eval     # chatbot evaluation + blind AI grading (background, 1-2 h)
#   bash scripts/ngw_server.sh evallog  # follow the evaluation log
#   bash scripts/ngw_server.sh update   # refresh live climate data (NASA POWER, NOAA; + river flow if CDS_API_KEY is set)
#   bash scripts/ngw_server.sh river-study # does river flow help explain or forecast cholera? (~2 min)
#   bash scripts/ngw_server.sh schedule # refresh live data every day at 06:15 (adds one line to your crontab)
#
# The server is bound to 127.0.0.1, so it is reachable only through the SSH
# tunnel (scripts/ngw-tunnel.ps1 forwards port 8000). Ollama must be running on
# the server with the model in OLLAMA_MODEL (default qwen2.5:14b).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p logs
PORT="${PORT:-8000}"
PY=".venv/bin/python"

need_venv() { [ -x "$PY" ] || { echo "Run: bash scripts/ngw_server.sh setup"; exit 1; }; }

case "${1:-}" in
  setup)
    command -v python3 >/dev/null || { echo "python3 not found"; exit 1; }
    python3 - <<'EOF'
import sys
if sys.version_info < (3, 10):
    sys.exit(f"Python 3.10+ needed, found {sys.version.split()[0]}")
EOF
    # Reuse .venv only if its Python works; a broken one (e.g. made by a Python
    # that no longer exists) is moved aside, not deleted.
    if [ -d .venv ] && ! .venv/bin/python -c "import sys" >/dev/null 2>&1; then
      old=".venv-broken-$(date +%Y%m%d%H%M%S)"
      echo "Existing .venv does not work; moving it to $old"
      mv .venv "$old"
    fi
    [ -d .venv ] || python3 -m venv .venv || {
      echo "Could not create a virtual environment. On Debian/Ubuntu this usually needs: sudo apt install python3-venv"
      exit 1; }
    .venv/bin/python -m pip install --upgrade pip -q
    .venv/bin/python -m pip install -e ".[dev]" -q
    if command -v ollama >/dev/null; then
      ollama list | grep -q "${OLLAMA_MODEL:-qwen2.5:14b}" || echo "WARNING: model ${OLLAMA_MODEL:-qwen2.5:14b} not in 'ollama list'; run: ollama pull ${OLLAMA_MODEL:-qwen2.5:14b}"
    else
      echo "WARNING: ollama command not found on this server"
    fi
    $PY -m src.pipeline.update_live || echo "WARNING: live climate update failed; the dashboard will show the outlook without live conditions"
    $PY chatbot.py --build-index
    $PY -m pytest -q tests | tail -2
    echo "Setup done. Next: bash scripts/ngw_server.sh start"
    ;;
  start)
    need_venv
    if [ -f logs/api.pid ] && kill -0 "$(cat logs/api.pid)" 2>/dev/null; then
      echo "Already running (pid $(cat logs/api.pid))"; exit 0
    fi
    nohup .venv/bin/uvicorn app.api.main:app --host 127.0.0.1 --port "$PORT" > logs/api.log 2>&1 &
    echo $! > logs/api.pid
    sleep 4
    bash "$0" status
    ;;
  restart)
    bash "$0" stop
    sleep 2
    bash "$0" start
    ;;
  status)
    if [ -f logs/api.pid ] && kill -0 "$(cat logs/api.pid)" 2>/dev/null; then
      echo "Running (pid $(cat logs/api.pid)) on 127.0.0.1:$PORT"
      curl -fsS "http://127.0.0.1:$PORT/health" && echo || echo "Health check failed; see logs/api.log"
    else
      echo "Not running"
    fi
    ;;
  stop)
    if [ -f logs/api.pid ] && kill "$(cat logs/api.pid)" 2>/dev/null; then echo "Stopped"; else echo "No server recorded in logs/api.pid"; fi
    rm -f logs/api.pid
    # Also stop an older copy started another way, which would keep serving old code on the port.
    if pkill -u "$(id -u)" -f "uvicorn app.api.main:app.*--port $PORT" 2>/dev/null; then echo "Stopped an older server on port $PORT"; fi
    ;;
  logs)
    tail -n 50 -f logs/api.log
    ;;
  eval)
    need_venv
    nohup bash -c '
      set -e
      PY=.venv/bin/python
      Q=data/eval/rag_eval_questions_v2.jsonl
      echo "=== run 1: hybrid retrieval ($(date)) ==="
      $PY scripts/evaluate_rag.py run --questions $Q
      echo "=== run 2: hybrid + reranker ($(date)) ==="
      $PY scripts/evaluate_rag.py run --questions $Q --rerank
      NEW=$(ls -d results/rag_eval_* | sort | tail -2)
      for d in $NEW results/rag_eval_20261209T0418Z; do
        echo "=== blind AI grading: $d ($(date)) ==="
        $PY scripts/grade_with_llm.py --dir "$d"
      done
      for d in $NEW; do
        s=$(ls "$d"/grading_sheet_llm_*.csv | head -1)
        echo "=== scores: $d ==="
        $PY scripts/evaluate_rag.py score --dir "$d" --sheet "$(basename "$s")"
      done
      old=results/rag_eval_20261209T0418Z
      s=$(ls $old/grading_sheet_llm_*.csv | head -1)
      echo "=== agreement: AI grader vs earlier Claude grades ==="
      $PY scripts/evaluate_rag.py score --dir $old --sheet "$(basename "$s")" --second $old/grading_sheet_grader2_claude.csv
      echo "=== ALL DONE ($(date)) ==="
    ' > logs/eval.log 2>&1 &
    echo "Evaluation started in the background (pid $!). It keeps running if you disconnect."
    echo "Follow it with: bash scripts/ngw_server.sh evallog"
    ;;
  evallog)
    tail -n 40 -f logs/eval.log
    ;;
  update)
    need_venv
    $PY -m src.pipeline.update_live
    if grep -qs '^CDS_API_KEY=.\+' .env; then
      $PY -m src.pipeline.ingest_glofas --start "$( [ -f data/live/river_discharge_monthly.csv ] && date -d '1 year ago' +%Y || echo 2000 )"
    else
      echo "River flow skipped: add CDS_API_KEY=... to .env (free account at ewds.climate.copernicus.eu)"
    fi
    ;;
  river-study)
    need_venv
    $PY scripts/analyze_river.py 2>&1 | tee logs/river_study.log
    ;;
  schedule)
    line="15 6 * * * cd $(pwd) && bash scripts/ngw_server.sh update >> logs/update.log 2>&1"
    ( crontab -l 2>/dev/null | grep -v 'ngw_server.sh update' ; echo "$line" ) | crontab -
    echo "Daily update scheduled: $line"
    ;;
  *)
    sed -n '2,15p' "$0"; exit 1
    ;;
esac
