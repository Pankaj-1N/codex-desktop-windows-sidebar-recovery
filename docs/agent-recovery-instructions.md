# Agent Recovery Instructions

Copy this whole file into an agentic AI chat when you want help using this repository to recover a broken Codex Desktop Windows sidebar.

## Goal

You are helping me recover the local Codex Desktop sidebar on Windows using this repository:

```text
https://github.com/Pankaj-1N/codex-desktop-windows-sidebar-recovery
```

The likely failure is that Codex chats still exist locally, but the sidebar project list, task grouping, session index, project names, or task titles are broken after an update, migration, reinstall, account switch, or Windows disk change.

Work carefully. Do not delete Codex data. Do not reinstall Codex. Do not overwrite backups. Do not touch unrelated source code repositories.

## Required Safety Rules

1. Treat `%USERPROFILE%\.codex` as private user data.
2. Do not print transcript bodies, screenshots, secrets, auth files, or full chat content.
3. Before any write, create or verify a backup.
4. Run dry runs first.
5. Apply structural sidebar recovery only when Codex Desktop is closed, or use the repository wrapper with `-WaitForExit`.
6. Do not use `-Force` unless the user explicitly accepts the overwrite risk.
7. If SQLite integrity is not `ok`, stop and report the issue.
8. If the repo is on an old Windows SID and Git reports dubious ownership, prefer per command `safe.directory` instead of changing global Git config.
9. Keep a concise log of what was checked, what was changed, where backups were created, and what commands were run.

## First Questions To Resolve Locally

Do not ask the user unless these cannot be discovered.

1. Where is the recovery repository on this machine?
2. Where is Codex home?
3. Is Codex Desktop currently running?
4. Does `%USERPROFILE%\.codex\state_5.sqlite` exist?
5. Does `%USERPROFILE%\.codex\.codex-global-state.json` exist?
6. Does `%USERPROFILE%\.codex\session_index.jsonl` exist?
7. Are there older backups under `%USERPROFILE%\.codex\backups`?
8. Are there old migration folders or old SSD copies that contain `.codex` data?

## Locate The Repository

Search likely drives if the path is unknown:

```powershell
Get-PSDrive -PSProvider FileSystem
Get-ChildItem -LiteralPath C:\,D:\,E:\,F:\,G:\,L:\ -Directory -ErrorAction SilentlyContinue |
  Where-Object { $_.Name -like "*codex*sidebar*" -or $_.Name -like "*sidebar*recovery*" } |
  Select-Object FullName,LastWriteTime
```

If not found, clone it:

```powershell
git clone https://github.com/Pankaj-1N/codex-desktop-windows-sidebar-recovery.git
cd codex-desktop-windows-sidebar-recovery
```

## Inspect Current State

Run these from the repository folder:

```powershell
git status --short --branch
python --version
Test-Path "$env:USERPROFILE\.codex\state_5.sqlite"
Test-Path "$env:USERPROFILE\.codex\.codex-global-state.json"
Test-Path "$env:USERPROFILE\.codex\session_index.jsonl"
```

If Git refuses because of old Windows ownership, use this pattern for Git commands:

```powershell
git -c safe.directory="FULL_REPO_PATH" -C "FULL_REPO_PATH" status --short --branch
```

## Run The Main Sidebar Dry Run

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\codex-sidebar-recovery.ps1
```

Expected healthy signs:

```text
sqlite_integrity: ok
real_threads_active: greater than 0
recoverable_projects: greater than 0
result: no changes written
```

If dry run reports useful project names and counts, continue.

If dry run shows zero real threads, inspect whether the active Codex home is different or whether the old data is on another disk.

## Apply The Main Sidebar Recovery

Use this when projects are missing, tasks are mixed, project folders are empty, the sidebar is stuck in flat task mode, or task rows are missing because `session_index.jsonl` is stale.

```powershell
.\scripts\codex-sidebar-recovery.ps1 -Apply -WaitForExit
```

If many chats were pinned as a temporary visibility workaround:

```powershell
.\scripts\codex-sidebar-recovery.ps1 -Apply -WaitForExit -UnpinAll
```

The script should wait while Codex is open. The user should close Codex with File then Exit. After the script finishes, reopen Codex Desktop.

## What The Main Recovery Repairs

It repairs these layers together:

1. SQLite health check.
2. Current project registry in `.codex-global-state.json`.
3. Thread to project assignments.
4. Project sidebar ordering.
5. Worktree consolidation into canonical parent projects.
6. Project display names from canonical recovered roots.
7. Sidebar render mode set to project mode.
8. Missing `session_index.jsonl` rows for active real threads.

## Optional Title Only Recovery

Use this only after grouping is correct, but task names are reset to long first prompts, generic names, or wrong old names.

Find historical `session_index.jsonl` files first. Good sources are usually:

```text
%USERPROFILE%\.codex\backups\windows-sidebar-recovery-YYYYmmdd-HHMMSS\session_index.jsonl
%USERPROFILE%\.codex\backups\manual-migration-project-index-repair-YYYYmmdd-HHMMSS\session_index.jsonl
OLD_MIGRATION_FOLDER\data\current-machine\latest\C\Users\USER\.codex\session_index.jsonl
```

Preview first:

```powershell
python .\scripts\restore-thread-titles.py `
  --codex-home "$env:USERPROFILE\.codex" `
  --historical-index "C:\Users\YOU\.codex\backups\windows-sidebar-recovery-YYYYmmdd-HHMMSS\session_index.jsonl" `
  --plan-output ".\title-recovery-plan.json"
```

Review counts:

```text
recoverable_title_changes
already_correct
left_unchanged_without_history
conflict_count
```

Apply only if the plan is credible:

```powershell
python .\scripts\restore-thread-titles.py `
  --codex-home "$env:USERPROFILE\.codex" `
  --historical-index "C:\Users\YOU\.codex\backups\windows-sidebar-recovery-YYYYmmdd-HHMMSS\session_index.jsonl" `
  --apply
```

This changes only:

```text
state_5.sqlite threads.title
session_index.jsonl thread_name
```

It must not change grouping, transcripts, archives, pins, or source repositories.

## Verify After Recovery

Run:

```powershell
.\scripts\codex-sidebar-recovery.ps1
python -m unittest discover -s tests -v
```

Check:

1. SQLite integrity is `ok`.
2. Project count and thread count look reasonable.
3. Codex Desktop shows projects.
4. Project task lists are not empty unless genuinely empty.
5. Worktree projects are grouped under the canonical project when safe.
6. Project names match canonical folder names.
7. Task names are readable if title recovery was applied.

## Rollback

If something looks wrong, do not keep experimenting on live data. Use the backup created by the recovery command.

List backups:

```powershell
.\scripts\restore-backup.ps1 -List
```

Preview rollback:

```powershell
.\scripts\restore-backup.ps1 -BackupPath "C:\Users\YOU\.codex\backups\windows-sidebar-recovery-YYYYmmdd-HHMMSS"
```

Apply rollback after closing Codex:

```powershell
.\scripts\restore-backup.ps1 -Apply -WaitForExit -BackupPath "C:\Users\YOU\.codex\backups\windows-sidebar-recovery-YYYYmmdd-HHMMSS"
```

## Final Report Format

End with a concise report:

```text
Repository used:
Codex home:
Dry run result:
Apply command used:
Backup path:
Projects recovered:
Real threads active:
Session index rows added:
Title rows changed:
Tests:
Remaining risks:
Next action for user:
```

Do not claim success unless the verification checks passed.
