# Recovery Guide

## Before You Start

Do not uninstall Codex Desktop, clear its application data, delete `%USERPROFILE%\.codex`, or share the database publicly.

The script needs only local metadata:

- `state_5.sqlite` for thread IDs, folders, timestamps, and thread type;
- `.codex-global-state.json` for sidebar and project state.

It does not open session JSONL transcript files.

## Step 1: Download or Clone

Download the repository ZIP from GitHub and extract it, or clone it:

```powershell
git clone https://github.com/YOUR_USERNAME/codex-desktop-windows-sidebar-recovery.git
cd codex-desktop-windows-sidebar-recovery
```

## Step 2: Allow the Script for This Window

```powershell
Set-ExecutionPolicy -Scope Process Bypass
```

This changes policy only for the current PowerShell process.

## Step 3: Diagnose Without Writing

```powershell
.\scripts\codex-sidebar-recovery.ps1
```

Healthy output includes:

```text
sqlite_integrity: ok
threads_total: greater than zero
real_threads_active: greater than zero
recoverable_projects: greater than zero
result: no changes written
```

Review the project names and thread counts. A worktree should normally be consolidated under its source repository rather than displayed as a separate project.

## Step 4: Repair Grouping

Keep the PowerShell window open, run:

```powershell
.\scripts\codex-sidebar-recovery.ps1 -Apply -WaitForExit
```

Then use **File > Exit** in Codex Desktop. The script waits until all Codex processes close, creates the backup, and writes the repaired state.

Reopen Codex only after PowerShell prints:

```text
result: recovery applied
Recovery finished. Reopen Codex Desktop and check the sidebar.
```

## If Chats Were Temporarily Mass-Pinned

Mass pinning is useful for proving the chats still exist, but it intentionally flattens the sidebar. Repair and remove those pins in one run:

```powershell
.\scripts\codex-sidebar-recovery.ps1 -Apply -WaitForExit -UnpinAll
```

This does not archive or delete threads.

## If Grouping Cannot Be Restored Yet

As a temporary visibility workaround, pin recent real chats:

```powershell
.\scripts\codex-sidebar-recovery.ps1 -Apply -WaitForExit -PinRecent 20
```

Do not combine `-PinRecent` with `-UnpinAll`.

## Custom Codex Home

```powershell
.\scripts\codex-sidebar-recovery.ps1 -CodexHome "D:\CustomCodexHome"
```

## Roll Back

List backups:

```powershell
.\scripts\restore-backup.ps1 -List
```

Apply one:

```powershell
.\scripts\restore-backup.ps1 `
  -Apply `
  -WaitForExit `
  -BackupPath "C:\Users\YOU\.codex\backups\windows-sidebar-recovery-YYYYmmdd-HHMMSS"
```

Rollback creates another small pre-restore safety copy before replacing anything.
