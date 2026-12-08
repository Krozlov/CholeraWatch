# Collects a read-only status snapshot of the NGW server checkout.
# Usage (from the project root):  .\scripts\ngw-status.ps1
# Writes the result to ngw-status.txt in the project root.
$remote = @'
cd ~/CholeraWatch || exit 1
echo "== host";      hostname; date
echo "== git";       git log --oneline -5; git status --short | head -20
echo "== models";    ls -la models/
echo "== figures";   ls -la paper/figures/ 2>/dev/null
echo "== results";   ls -la results/ outputs/ 2>/dev/null
echo "== recent csv/json/pkl outside .venv"
find . \( -name '*.csv' -o -name '*.json' -o -name '*.pkl' -o -name '*.parquet' \) -not -path './.venv/*' -not -path './node_modules/*' -not -path './app/dashboard/*' -printf '%TY-%Tm-%Td %TH:%TM  %8s  %p\n' 2>/dev/null | sort | tail -30
echo "== data";      ls -la data/raw data/processed data/boundaries 2>/dev/null
echo "== logs";      ls -la *.log logs/ 2>/dev/null
echo "== tests";     .venv/bin/python -m pytest -q 2>&1 | tail -5
echo "== ollama";    (ollama list 2>/dev/null || echo "ollama not on PATH")
echo "== gpu";       (nvidia-smi --query-gpu=name,memory.used,memory.total,utilization.gpu --format=csv 2>/dev/null || echo "nvidia-smi unavailable")
echo "== old path ~/ChoLeRa"; ls -la ~/ChoLeRa 2>/dev/null | head; ls -la ~/ChoLeRa/models 2>/dev/null
'@
$out = Join-Path (Split-Path $PSScriptRoot -Parent) "ngw-status.txt"
$remote -replace "`r","" | ssh ngw "bash -s" *> $out
Write-Host "Saved to $out"
