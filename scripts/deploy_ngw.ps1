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
# data/raw plus the built dashboard; also the district files for the District map and
# World Bank pages when they exist (they come from the open-data pipeline, not from git).
$extraPaths = @("data/raw", "app/dashboard/dist")
foreach ($f in @("data/processed/district_annual_health.csv", "data/processed/merged_panel.csv")) {
    if (Test-Path $f) { $extraPaths += $f } else { Write-Host "Note: $f not found; the District map page will say its data are unavailable." }
}
tar -czf $extra @extraPaths

function Invoke-Checked([string]$what, [scriptblock]$cmd) {
    & $cmd
    if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE); see the messages above." }
}

Write-Host "Copying to ${Server}:~/$RemoteDir ..."
Invoke-Checked "Creating the folder on $Server" { ssh $Server "mkdir -p ~/$RemoteDir" }
Invoke-Checked "Copying files" { scp $code $extra "${Server}:~/$RemoteDir/" }
Remove-Item $code, $extra
# sed strips Windows line endings from shell scripts in case git converted them.
Invoke-Checked "Setup on $Server" {
    ssh $Server "cd ~/$RemoteDir && tar -xzf cw_code.tar.gz && tar -xzf cw_extra.tar.gz && rm -f cw_code.tar.gz cw_extra.tar.gz && sed -i 's/\r`$//' scripts/*.sh && bash scripts/ngw_server.sh setup"
}

Write-Host ""
Write-Host "Done. Restart it with:   ssh $Server `"cd ~/$RemoteDir && bash scripts/ngw_server.sh restart`""
Write-Host "Then open the tunnel (.\scripts\ngw-tunnel.ps1) and browse to http://localhost:8000"
