#!/usr/bin/env bash
# Forward NGW Ollama (Qwen) and optional app ports to localhost.
# Usage: ./scripts/ngw-tunnel.sh   (foreground; Ctrl+C to stop)

set -euo pipefail

if ! ssh -G ngw >/dev/null 2>&1; then
  echo "SSH config Host 'ngw' not found. Add i.pt-ngw.com:225 as Host ngw." >&2
  exit 1
fi

echo "Tunneling 11434 (Ollama/Qwen), 8000 (API), 5173 (dashboard) via ngw..."
exec ssh -N -o ExitOnForwardFailure=yes \
  -L 11434:127.0.0.1:11434 \
  -L 8000:127.0.0.1:8000 \
  -L 5173:127.0.0.1:5173 \
  ngw
