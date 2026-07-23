[CmdletBinding()]
param(
    [switch]$Apply,
    [switch]$WaitForExit,
    [switch]$Force,
    [ValidateRange(0, 1000)]
    [int]$PinRecent = 0,
    [switch]$UnpinAll,
    [string]$CodexHome = (Join-Path $HOME ".codex"),
    [string]$PythonPath
)

$ErrorActionPreference = "Stop"

function Find-Python {
    param([string]$RequestedPath)

    $candidates = @()
    if ($RequestedPath) {
        $candidates += ,@($RequestedPath)
    }
    $candidates += ,@("py", "-3")
    $candidates += ,@("python")
    $candidates += ,@("python3")

    foreach ($candidate in $candidates) {
        $exe = $candidate[0]
        $prefix = @($candidate | Select-Object -Skip 1)
        $command = Get-Command $exe -ErrorAction SilentlyContinue
        if (-not $command) {
            continue
        }
        & $command.Source @prefix -c "import sqlite3, sys; assert sys.version_info >= (3, 10)" 2>$null
        if ($LASTEXITCODE -eq 0) {
            return @{ Exe = $command.Source; Prefix = $prefix }
        }
    }
    throw "Python 3.10+ with sqlite3 was not found. Install Python from python.org, then retry."
}

function Get-CodexDesktopProcess {
    Get-CimInstance Win32_Process | Where-Object {
        (
            $_.Name -ieq "ChatGPT.exe" -and
            ($_.CommandLine -match "OpenAI\.Codex|\\Codex\\web\\Codex|prod=Codex")
        ) -or
        $_.Name -ieq "Codex.exe" -or (
            $_.Name -ieq "codex.exe" -and
            ($_.CommandLine -match "app-server|OpenAI\.Codex|WindowsApps|resources\\codex\.exe")
        )
    }
}

function Wait-ForCodexExit {
    while ($true) {
        $running = @(Get-CodexDesktopProcess)
        if (-not $running) {
            Start-Sleep -Seconds 2
            if (-not @(Get-CodexDesktopProcess)) {
                return
            }
        }
        Start-Sleep -Seconds 1
    }
}

if ($UnpinAll -and $PinRecent -gt 0) {
    throw "-UnpinAll and -PinRecent cannot be used together."
}

if ($Apply) {
    $codexRunning = [bool]@(Get-CodexDesktopProcess)
    if ($codexRunning -and $WaitForExit) {
        Write-Host "Codex Desktop is running. This window will wait; use File > Exit in Codex." -ForegroundColor Yellow
        Wait-ForCodexExit
    }
    elseif ($codexRunning -and -not $Force) {
        throw "Codex Desktop is running. Quit it first, or rerun with -WaitForExit. Use -Force only if you accept overwrite risk."
    }
}

$python = Find-Python -RequestedPath $PythonPath
$core = Join-Path $PSScriptRoot "recovery_core.py"
$arguments = @($python.Prefix) + @($core, "--codex-home", $CodexHome)
if ($Apply) {
    $arguments += "--apply"
}
if ($PinRecent -gt 0) {
    $arguments += @("--pin-recent", $PinRecent)
}
if ($UnpinAll) {
    $arguments += "--unpin-all"
}

& $python.Exe @arguments
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

if ($Apply) {
    Write-Host "Recovery finished. Reopen Codex Desktop and check the sidebar." -ForegroundColor Green
}
