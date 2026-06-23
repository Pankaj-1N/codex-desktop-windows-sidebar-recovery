[CmdletBinding()]
param(
    [switch]$List,
    [switch]$Apply,
    [switch]$WaitForExit,
    [switch]$Force,
    [string]$BackupPath,
    [string]$CodexHome = (Join-Path $HOME ".codex")
)

$ErrorActionPreference = "Stop"
$backupRoot = Join-Path $CodexHome "backups"

if ($List) {
    Get-ChildItem -LiteralPath $backupRoot -Directory -Filter "windows-sidebar-recovery-*" -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending |
        Select-Object FullName, LastWriteTime
    exit 0
}

if (-not $BackupPath) {
    throw "Provide -BackupPath, or use -List to see available backups."
}

$resolvedRoot = [IO.Path]::GetFullPath($backupRoot).TrimEnd('\') + '\'
$resolvedBackup = [IO.Path]::GetFullPath($BackupPath).TrimEnd('\') + '\'
if (-not $resolvedBackup.StartsWith($resolvedRoot, [StringComparison]::OrdinalIgnoreCase)) {
    throw "BackupPath must be inside $backupRoot"
}

$stateBackup = Join-Path $BackupPath ".codex-global-state.json"
$dbBackup = Join-Path $BackupPath "state_5.sqlite"
if (-not (Test-Path -LiteralPath $stateBackup) -or -not (Test-Path -LiteralPath $dbBackup)) {
    throw "Backup is incomplete. Expected .codex-global-state.json and state_5.sqlite."
}

if (-not $Apply) {
    Write-Host "Dry run only. The following backup is ready to restore:"
    Write-Host $BackupPath
    Write-Host "Rerun with -Apply after closing Codex Desktop."
    exit 0
}

$running = [bool](Get-Process -Name Codex -ErrorAction SilentlyContinue)
if ($running -and $WaitForExit) {
    Write-Host "Waiting for Codex Desktop to exit..." -ForegroundColor Yellow
    while (Get-Process -Name Codex -ErrorAction SilentlyContinue) {
        Start-Sleep -Seconds 1
    }
    Start-Sleep -Seconds 2
}
elseif ($running -and -not $Force) {
    throw "Codex Desktop is running. Quit it first or use -WaitForExit."
}

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$preRestore = Join-Path $backupRoot "pre-restore-$stamp"
New-Item -ItemType Directory -Path $preRestore -ErrorAction Stop | Out-Null
Copy-Item -LiteralPath (Join-Path $CodexHome ".codex-global-state.json") -Destination $preRestore
Copy-Item -LiteralPath (Join-Path $CodexHome "state_5.sqlite") -Destination $preRestore

Copy-Item -LiteralPath $stateBackup -Destination (Join-Path $CodexHome ".codex-global-state.json") -Force
Copy-Item -LiteralPath $dbBackup -Destination (Join-Path $CodexHome "state_5.sqlite") -Force
Write-Host "Backup restored. Previous files were saved to $preRestore" -ForegroundColor Green
