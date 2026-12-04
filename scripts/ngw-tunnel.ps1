# Forward NGW services to localhost for local dev (Ollama/Qwen, API, dashboard).
# Usage: powershell -ExecutionPolicy Bypass -File scripts/ngw-tunnel.ps1

Write-Host "Tunneling 11434 (Ollama/Qwen), 8000 (API), 5173 (dashboard) via ngw..."
Write-Host "Press Ctrl+C to stop."

ssh -N -o ExitOnForwardFailure=yes `
  -L 11434:127.0.0.1:11434 `
  -L 8000:127.0.0.1:8000 `
  -L 5173:127.0.0.1:5173 `
  ngw
