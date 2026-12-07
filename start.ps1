# One command to run Content Lab locally (Windows).
#
#   powershell -ExecutionPolicy Bypass -File .\start.ps1           start and open the browser
#   powershell -ExecutionPolicy Bypass -File .\start.ps1 -NoOpen   without opening a browser
#
# Only Postgres, Redis and MinIO run in Docker (prebuilt images, seconds to start). The API and
# the web app run directly from this checkout, so code changes need no image rebuild.
# Ctrl+C (or closing this window) stops the API and web app; the containers keep running
# (docker compose -f infra/docker-compose.yml down stops them).
param([switch]$NoOpen)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$logs = Join-Path $PSScriptRoot ".dev-stack"
New-Item -ItemType Directory -Force -Path $logs | Out-Null

function Step($text) { Write-Host "`n==> $text" -ForegroundColor Cyan }
function Fail($text) { Write-Host "`nERROR: $text" -ForegroundColor Red; exit 1 }

Step "Checking tools"
foreach ($tool in "docker", "poetry", "pnpm", "ffmpeg") {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Fail "'$tool' is not installed or not on PATH (see README prerequisites)."
    }
}
docker info *> $null
if ($LASTEXITCODE -ne 0) { Fail "Docker is not running. Start Docker Desktop and run start.ps1 again." }

if (-not (Test-Path ".env")) { Copy-Item "infra/.env.example" ".env"; Write-Host "Created .env from infra/.env.example" }

Step "Starting Postgres, Redis and MinIO"
docker compose -f infra/docker-compose.yml up -d postgres redis minio minio-init | Out-Null
if ($LASTEXITCODE -ne 0) { Fail "docker compose could not start the containers." }
for ($i = 0; $i -lt 60; $i++) {
    $id = docker compose -f infra/docker-compose.yml ps -q postgres
    if ((docker inspect -f '{{.State.Health.Status}}' $id) -eq "healthy") { break }
    Start-Sleep -Seconds 1
}

Step "Installing dependencies (first run only)"
Push-Location apps/api
poetry env info -p *> $null
if ($LASTEXITCODE -ne 0) { poetry install --no-interaction; if ($LASTEXITCODE -ne 0) { Fail "poetry install failed" } }
Pop-Location
if (-not (Test-Path "node_modules")) { pnpm install --frozen-lockfile; if ($LASTEXITCODE -ne 0) { Fail "pnpm install failed" } }

Step "Database migrations + demo data"
Push-Location apps/api
poetry run alembic upgrade head
if ($LASTEXITCODE -ne 0) { Pop-Location; Fail "migrations failed" }
poetry run python ../../scripts/seed_quick_reel_demo.py
if ($LASTEXITCODE -ne 0) { Pop-Location; Fail "demo seed failed" }
Pop-Location

# Voice: real speech with ELEVENLABS_API_KEY in .env, otherwise a test tone so reels are never silent.
$envText = Get-Content ".env" -Raw
if ($envText -notmatch "(?m)^ELEVENLABS_API_KEY=.+" -and $envText -notmatch "(?m)^TTS_PROVIDER=") {
    $env:TTS_PROVIDER = "mock"
}

Step "Starting API (:8000) and web app (:3000) - logs in .dev-stack\"
$api = Start-Process -FilePath "poetry" -ArgumentList "run", "uvicorn", "content_lab_api.main:app", "--port", "8000" `
    -WorkingDirectory (Join-Path $PSScriptRoot "apps/api") -NoNewWindow -PassThru `
    -RedirectStandardOutput (Join-Path $logs "api.log") -RedirectStandardError (Join-Path $logs "api.err.log")
$web = Start-Process -FilePath "pnpm" -ArgumentList "--filter", "web", "dev" -WorkingDirectory $PSScriptRoot `
    -NoNewWindow -PassThru -RedirectStandardOutput (Join-Path $logs "web.log") -RedirectStandardError (Join-Path $logs "web.err.log")

try {
    $ready = $false
    for ($i = 0; $i -lt 120; $i++) {
        if ($api.HasExited) { Fail "API stopped; see .dev-stack\api.err.log" }
        if ($web.HasExited) { Fail "Web app stopped; see .dev-stack\web.err.log" }
        try {
            Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 "http://127.0.0.1:8000/health" | Out-Null
            Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 "http://127.0.0.1:3000" | Out-Null
            $ready = $true
            break
        }
        catch { Start-Sleep -Seconds 1 }
    }
    if (-not $ready) { Fail "Timed out waiting for the API / web app; see .dev-stack\ logs." }
    Write-Host "`nContent Lab is running: http://127.0.0.1:3000  (Ctrl+C to stop)" -ForegroundColor Green
    if (-not $NoOpen) { Start-Process "http://127.0.0.1:3000" }
    Wait-Process -Id $api.Id, $web.Id
}
finally {
    foreach ($proc in $api, $web) {
        if ($proc -and -not $proc.HasExited) {
            # Stop the whole tree (poetry -> uvicorn, pnpm -> next).
            & taskkill /PID $proc.Id /T /F *> $null
            if (-not $IsWindows -and -not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
        }
    }
}
