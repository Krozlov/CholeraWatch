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
#   bash scripts/ngw_server.sh docker-up      # Docker: load balancer + 3 API replicas + daily updater (instead of start)
#   bash scripts/ngw_server.sh docker-status  # which replicas answer
#   bash scripts/ngw_server.sh docker-bench   # throughput with 1/2/3 replicas and a replica crash during load (~3 min)
#   bash scripts/ngw_server.sh docker-down
#   bash scripts/ngw_server.sh docker-nets    # address ranges already used by Docker networks (docker-up picks a free one itself)
#   bash scripts/ngw_server.sh ray-bench     # model selection on Ray workers: speed-up and fault tolerance (background, ~20 min)
#   bash scripts/ngw_server.sh ray-benchlog  # follow the Ray benchmark log
#   bash scripts/ngw_server.sh public-up     # public https link to the Docker dashboard (Cloudflare quick tunnel, no open port)
#   bash scripts/ngw_server.sh public-url    # print that link again
#   bash scripts/ngw_server.sh public-down   # take the public link down
#   bash scripts/ngw_server.sh update   # refresh live weather (NASA POWER), ENSO/IOD (NOAA) and river flow (GloFAS via Open-Meteo)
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

# Docker network range and Ollama address. The server is shared, so the range is taken from
# our existing network or picked free by scripts/docker_net.py; shell variables override .env.
cw_env() {
  if docker network inspect cholerawatch_cw >/dev/null 2>&1; then
    CW_SUBNET=$(docker network inspect cholerawatch_cw -f '{{range .IPAM.Config}}{{.Subnet}}{{end}}')
    CW_GATEWAY=$(docker network inspect cholerawatch_cw -f '{{range .IPAM.Config}}{{.Gateway}}{{end}}')
  elif [ -z "${CW_SUBNET:-}" ]; then
    read -r CW_SUBNET CW_GATEWAY < <(python3 scripts/docker_net.py)
  fi
  export CW_SUBNET CW_GATEWAY
  export OLLAMA_HOST="${CW_OLLAMA_HOST:-http://$CW_GATEWAY:11434}"
  echo "Docker network $CW_SUBNET, Ollama via $OLLAMA_HOST"
}
docker_running() {
  [ -n "$(docker compose ps -q --status running lb 2>/dev/null)" ] || { echo "Docker deployment is not running; run: bash scripts/ngw_server.sh docker-up"; exit 1; }
}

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
    .venv/bin/python -m pip install -r requirements.txt -q
    .venv/bin/python -m pip install -r requirements-distributed.txt -q
    if command -v ollama >/dev/null; then
      ollama list | grep -q "${OLLAMA_MODEL:-qwen2.5:14b}" || echo "WARNING: model ${OLLAMA_MODEL:-qwen2.5:14b} not in 'ollama list'; run: ollama pull ${OLLAMA_MODEL:-qwen2.5:14b}"
    else
      echo "WARNING: ollama command not found on this server"
    fi
    $PY scripts/update_live.py || echo "WARNING: live update failed; the dashboard will show the outlook without live conditions"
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
      for d in $NEW; do
        echo "=== blind AI grading: $d ($(date)) ==="
        $PY scripts/grade_with_llm.py --dir "$d"
      done
      for d in $NEW; do
        s=$(ls "$d"/grading_sheet_llm_*.csv | head -1)
        echo "=== scores: $d ==="
        $PY scripts/evaluate_rag.py score --dir "$d" --sheet "$(basename "$s")"
      done
      echo "=== ALL DONE ($(date)) ==="
    ' > logs/eval.log 2>&1 &
    echo "Evaluation started in the background (pid $!). It keeps running if you disconnect."
    echo "Follow it with: bash scripts/ngw_server.sh evallog"
    ;;
  evallog)
    tail -n 40 -f logs/eval.log
    ;;
  docker-up)
    # Distributed deployment: load balancer + API replicas + updater (+ Ollama with: --profile gpu)
    bash "$0" stop >/dev/null 2>&1 || true
    cw_env
    docker compose up -d --build "${@:2}"
    # nginx looks up the replica addresses only when it starts, so restart it after the replicas are recreated
    docker compose restart lb
    docker compose ps
    ;;
  docker-down)
    cw_env >/dev/null
    docker compose down
    ;;
  public-up)
    # Needs docker-up first. The tunnel connects out to Cloudflare, so no port is opened on the server.
    curl -fs http://127.0.0.1:${PORT:-8000}/health/live >/dev/null || { echo "Nothing answers on 127.0.0.1:${PORT:-8000}. Run docker-up first."; exit 1; }
    docker rm -f cholerawatch-public >/dev/null 2>&1 || true
    docker run -d --name cholerawatch-public --network host --restart unless-stopped \
      cloudflare/cloudflared:latest tunnel --no-autoupdate --url http://127.0.0.1:${PORT:-8000} >/dev/null
    echo "Waiting for the public link..."
    for i in $(seq 1 30); do
      url=$(docker logs cholerawatch-public 2>&1 | grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' | head -1 || true)
      [ -n "$url" ] && break
      sleep 2
    done
    [ -n "${url:-}" ] && echo "Public dashboard: $url" || echo "No link yet. Try: bash scripts/ngw_server.sh public-url"
    echo "Anyone with this link can use the dashboard and the chatbot. Take it down with: bash scripts/ngw_server.sh public-down"
    ;;
  public-url)
    docker logs cholerawatch-public 2>&1 | grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' | tail -1 || echo "Not running. Run public-up."
    ;;
  public-down)
    docker rm -f cholerawatch-public && echo "Public link removed."
    ;;
  docker-nets)
    docker network inspect $(docker network ls -q) --format '{{range .IPAM.Config}}{{.Subnet}}{{end}}  {{.Name}}' | sort
    ;;
  docker-status)
    docker_running
    docker compose ps
    for i in 1 2 3 4 5 6; do curl -s -o /dev/null -D - http://127.0.0.1:${PORT:-8000}/health/live | grep -i x-served-by; done
    ;;
  docker-scale)
    cw_env >/dev/null
    docker compose up -d --scale api="${2:-3}" --no-recreate && docker compose restart lb && docker compose ps
    ;;
  docker-bench)
    # Scaling (1, 2, 3 replicas, 20 s of load each) and a replica crash during a 40 s run.
    # Results: results/distributed_serving/ (benchmark_runs.csv, per-request and per-second logs).
    docker_running
    rm -rf results/distributed_serving   # keep only this run
    bash "$0" docker-scale 3 >/dev/null && sleep 15
    $PY scripts/serving_benchmark.py --label 3-replicas
    $PY scripts/serving_benchmark.py --label crash-one-replica --crash cholerawatch-api-2 --crash-after 5 --duration 40
    sleep 10
    bash "$0" docker-scale 2 >/dev/null && sleep 15
    $PY scripts/serving_benchmark.py --label 2-replicas
    bash "$0" docker-scale 1 >/dev/null && sleep 15
    $PY scripts/serving_benchmark.py --label 1-replica
    bash "$0" docker-scale 3 >/dev/null
    echo "Done; back to 3 replicas. Results in results/distributed_serving/"
    ;;
  ray-bench)
    need_venv
    shift
    # The weekly feature tables are built from data/raw and are not copied by the deploy script.
    nohup bash -c '
      [ -f data/processed/features_h1.csv ] || { .venv/bin/python 01_preprocess.py && .venv/bin/python 02_build_dataset.py; }
      .venv/bin/python scripts/ray_benchmark.py "$@"
    ' ray-bench "$@" > logs/ray_bench.log 2>&1 &
    echo "Ray benchmark started in the background (pid $!). It keeps running if you disconnect."
    echo "Follow it with: bash scripts/ngw_server.sh ray-benchlog"
    ;;
  ray-benchlog)
    tail -n 40 -f logs/ray_bench.log
    ;;
  update)
    need_venv
    $PY scripts/update_live.py
    ;;
  schedule)
    line="15 6 * * * cd $(pwd) && bash scripts/ngw_server.sh update >> logs/update.log 2>&1"
    ( crontab -l 2>/dev/null | grep -v 'ngw_server.sh update' ; echo "$line" ) | crontab -
    echo "Daily update scheduled: $line"
    ;;
  *)
    sed -n '2,23p' "$0"; exit 1
    ;;
esac
