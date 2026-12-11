# Copy CholeraWatch to the NGW server and set it up there.
#
# Run on your PC from the project folder (PowerShell):
#     .\scripts\deploy_ngw.ps1              # build dashboard, copy, install
#     .\scripts\deploy_ngw.ps1 -SkipBuild   # reuse the existing app\dashboard\dist
#
# What it copies: the committed code (git archive of HEAD, so commit first),
# plus two git-ignored folders the server needs: data\raw (the real data) and
# app\dashboard\dist (the built dashboard). It never copies .env or .venv-local.
# Then it runs scripts/ngw_server.sh setup on the server.

param(
    [switch]$SkipBuild,
    [string]$Server = "ngw",
    [string]$RemoteDir = "CholeraWatch"
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$dirty = git status --porcelain --untracked-files=no
if ($dirty) { Write-Warning "You have uncommitted changes; only committed code is copied." }

if (-not $SkipBuild) {
    Write-Host "Building the dashboard..."
    Push-Location app/dashboard
    npm install
    npm run build
    Pop-Location
}
if (-not (Test-Path app/dashboard/dist/index.html)) { throw "app/dashboard/dist is missing; run without -SkipBuild." }
if (-not (Test-Path data/raw/icddrb_monthly_cholera.csv)) { throw "data/raw/icddrb_monthly_cholera.csv is missing." }

$code  = Join-Path $env:TEMP "cw_code.tar.gz"
$extra = Join-Path $env:TEMP "cw_extra.tar.gz"
Write-Host "Packing..."
git archive --format=tar.gz -o $code HEAD
tar -czf $extra data/raw app/dashboard/dist

Write-Host "Copying to ${Server}:~/$RemoteDir ..."
ssh $Server "mkdir -p ~/$RemoteDir"
scp $code $extra "${Server}:~/$RemoteDir/"
ssh $Server "cd ~/$RemoteDir && tar -xzf cw_code.tar.gz && tar -xzf cw_extra.tar.gz && rm -f cw_code.tar.gz cw_extra.tar.gz && bash scripts/ngw_server.sh setup"
Remove-Item $code, $extra

Write-Host ""
Write-Host "Done. Start it with:   ssh $Server `"cd ~/$RemoteDir && bash scripts/ngw_server.sh start`""
Write-Host "Then open the tunnel (.\scripts\ngw-tunnel.ps1) and browse to http://localhost:8000"
