# Opens Content Lab on Windows: get the latest main, install anything new, restart the app,
# open the browser. If the update can't be done (offline, GitHub down, a failed install),
# the version already on this computer is started instead.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start-windows.ps1
#
# The two servers run with no window, so there is nothing to close. Add -Stop to shut them down;
# opening the app again also replaces them. What they print goes to .content-lab/logs.
#
# The data folder (.content-lab: saved keys, database, reels) is git-ignored and never touched.
param(
    [string]$Root = (Split-Path -Parent $PSScriptRoot),
    [switch]$UpdateOnly,
    # Restart without opening a browser tab (used by the automatic update after a merge).
    [switch]$NoBrowser,
    [switch]$Stop
)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $Root
$python = Join-Path $Root '.venv\Scripts\python.exe'
$stampFile = Join-Path $Root '.content-lab\installed-deps.txt'
$env:GIT_TERMINAL_PROMPT = '0'
$env:GCM_INTERACTIVE = 'never'

function Get-DependencyStamp {
    $files = @('package.json', 'pnpm-lock.yaml', 'pnpm-workspace.yaml') +
        @(git ls-files 'apps/*/package.json' 'packages/*package.json' 'packages/*pyproject.toml')
    ($files | Where-Object { Test-Path -LiteralPath $_ } |
        ForEach-Object { "$_ " + (Get-FileHash -LiteralPath $_).Hash }) -join "`n"
}

function Install-Dependencies {
    if (-not (Test-Path -LiteralPath $python)) {
        py -3 -m venv .venv
        if ($LASTEXITCODE -ne 0) { return $false }
    }
    # Two passes: the packages name each other by path, which pip won't mix with editable installs.
    $folders = @(git ls-files 'packages/*pyproject.toml' | ForEach-Object { './' + ($_ -replace '/pyproject\.toml$', '') })
    & $python -m pip install --quiet --disable-pip-version-check @folders | Out-Host
    if ($LASTEXITCODE -ne 0) { return $false }
    $editable = @($folders | ForEach-Object { '-e'; $_ })
    & $python -m pip install --quiet --disable-pip-version-check --no-deps @editable | Out-Host
    if ($LASTEXITCODE -ne 0) { return $false }
    pnpm install --frozen-lockfile | Out-Host
    return ($LASTEXITCODE -eq 0)
}

function Update-App {
    if ((git rev-parse --abbrev-ref HEAD) -ne 'main') {
        Write-Host 'This folder is not on the main version, so it was not updated.'
        return
    }
    $before = git rev-parse HEAD
    Write-Host 'Checking for a new version...'
    git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=20 fetch --quiet origin main
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Could not reach GitHub. Starting the version you already have.'
    }
    else {
        git merge --ff-only --quiet origin/main
        if ($LASTEXITCODE -ne 0) {
            Write-Host 'The new version could not be applied. Starting the version you already have.'
        }
        elseif ($before -ne (git rev-parse HEAD)) { Write-Host 'Updated to the latest version.' }
        else { Write-Host 'Already up to date.' }
    }

    $wanted = Get-DependencyStamp
    $installed = ''
    if (Test-Path -LiteralPath $stampFile) { $installed = [IO.File]::ReadAllText($stampFile) }
    if ($wanted -eq $installed) { return }
    Write-Host 'Installing what the app needs. This can take a few minutes...'
    if (Install-Dependencies) {
        New-Item -ItemType Directory -Force (Split-Path -Parent $stampFile) | Out-Null
        [IO.File]::WriteAllText($stampFile, $wanted)
    }
    else {
        Write-Host 'The install did not finish. Starting the version you had before.'
        # --keep refuses rather than overwrite anything edited in this folder.
        if ($before -ne (git rev-parse HEAD)) { git reset --keep --quiet $before }
    }
}

# Stop the copy of Content Lab that is still running, and nothing else.
function Stop-OldApp {
    $all = @{}
    Get-CimInstance Win32_Process | ForEach-Object { $all[[int]$_.ProcessId] = $_ }
    $shells = 'cmd.exe', 'node.exe', 'python.exe', 'python3.11.exe', 'python3.12.exe', 'python3.13.exe'
    $ports = Get-NetTCPConnection -State Listen -LocalPort 3000, 8000 -ErrorAction SilentlyContinue
    foreach ($id in ($ports | Select-Object -ExpandProperty OwningProcess -Unique)) {
        $process = $all[[int]$id]
        if (-not $process) { continue }
        $line = [string]$process.CommandLine
        if (-not ($line.Contains('content_lab_factory.server:app') -or $line.Contains($Root))) {
            Write-Host "Another program ($($process.Name)) is using a port Content Lab needs. Close it and try again."
            return $false
        }
        while ($true) {
            $parent = $all[[int]$process.ParentProcessId]
            if (-not $parent -or $shells -notcontains $parent.Name -or
                $parent.CreationDate -gt $process.CreationDate) { break }
            $process = $parent
        }
        taskkill /PID $process.ProcessId /T /F | Out-Null
    }
    foreach ($i in 1..20) {
        if (-not (Get-NetTCPConnection -State Listen -LocalPort 3000, 8000 -ErrorAction SilentlyContinue)) { return $true }
        Start-Sleep -Milliseconds 500
    }
    Write-Host 'The old copy of Content Lab did not close. Restart the computer and try again.'
    return $false
}

function Start-Hidden([string]$Command, [string]$Log) {
    Start-Process cmd.exe -WindowStyle Hidden -WorkingDirectory $Root -ArgumentList "/c $Command > .content-lab\logs\$Log 2>&1"
}

if ($UpdateOnly) { Update-App; exit 0 }
if ($Stop) {
    if (-not (Stop-OldApp)) { exit 1 }
    Write-Host 'Content Lab is stopped.'
    Start-Sleep -Seconds 2
    exit 0
}
if (-not (Stop-OldApp)) { exit 1 }
Update-App
Write-Host 'Starting Content Lab. This window closes by itself...'
New-Item -ItemType Directory -Force .content-lab\logs | Out-Null
Start-Hidden '.venv\Scripts\python.exe -m uvicorn content_lab_factory.server:app --host 127.0.0.1 --port 8000' 'service.log'
Start-Hidden 'pnpm dev' 'web.log'
foreach ($i in 1..60) {
    # Goes through the web app to the service, so a 200 means both are up.
    $code = curl.exe -s -o NUL -w '%{http_code}' --max-time 60 http://127.0.0.1:3000/api/factory/settings/keys
    if ($code -eq '200') {
        if (-not $NoBrowser) { Start-Process 'http://127.0.0.1:3000/' }
        exit 0
    }
    Start-Sleep -Seconds 2
}
Write-Host 'Content Lab did not start. The last lines it printed:'
Get-Content .content-lab\logs\service.log, .content-lab\logs\web.log -Tail 10 -ErrorAction SilentlyContinue
exit 1
