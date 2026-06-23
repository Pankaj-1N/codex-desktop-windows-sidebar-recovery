# Codex Desktop Windows Sidebar Recovery

Unofficial, local-only recovery tool for a Codex Desktop problem on Windows where chats still exist in `~/.codex/state_5.sqlite`, but the sidebar shows no chats or displays every recovered chat in one mixed pinned list.

This project repairs the **current Windows project registry**, including `local-projects`, `thread-project-assignments`, `project-writable-roots`, and the current sidebar ordering format. It also understands Codex worktrees and groups them under their original project when that relationship can be recovered safely.

> This is not an OpenAI product. It is an independent recovery utility. Always run the dry-run first.

## Symptoms

- Codex Desktop shows `No chats` after an update.
- Search or local tools can still find old threads.
- Pinning chats makes them visible, but every project is mixed together.
- The SQLite database passes its integrity check, yet the app reports zero saved projects.
- An older recovery script restores legacy keys but does not restore project grouping in a newer Windows build.

## What It Repairs

- Confirms the local SQLite database is healthy.
- Counts active user/project threads without printing transcript bodies.
- Rebuilds the current local project registry from surviving thread folder metadata.
- Rebuilds explicit thread-to-project assignments.
- Rebuilds project sidebar order in the current object format.
- Resolves Codex worktree folders back to their parent repository when possible.
- Preserves known projectless chats.
- Optionally removes mass pins used as a temporary visibility workaround.
- Creates a restorable backup before every apply run.

It does **not** delete chats, upload data, modify source repositories, or read session transcript files.

## Requirements

- Windows 10 or Windows 11
- PowerShell 5.1 or newer
- Python 3.10 or newer with the standard `sqlite3` module
- Codex Desktop local data under `%USERPROFILE%\.codex`

## Quick Start

Open PowerShell in the repository folder.

### 1. Dry run

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\codex-sidebar-recovery.ps1
```

Confirm that:

- `sqlite_integrity` is `ok`;
- thread counts are greater than zero;
- the listed project names and counts look reasonable.

### 2. Apply the repair

If Codex Desktop is open, this command waits safely while you close it with **File > Exit**:

```powershell
.\scripts\codex-sidebar-recovery.ps1 -Apply -WaitForExit
```

If a previous workaround pinned nearly every recovered chat and left them mixed together:

```powershell
.\scripts\codex-sidebar-recovery.ps1 -Apply -WaitForExit -UnpinAll
```

After the script says recovery finished, reopen Codex Desktop.

## Backups and Rollback

Apply mode creates a backup under:

```text
%USERPROFILE%\.codex\backups\windows-sidebar-recovery-YYYYmmdd-HHMMSS\
```

List available backups:

```powershell
.\scripts\restore-backup.ps1 -List
```

Preview a rollback:

```powershell
.\scripts\restore-backup.ps1 -BackupPath "C:\Users\YOU\.codex\backups\windows-sidebar-recovery-YYYYmmdd-HHMMSS"
```

Apply a rollback after closing Codex:

```powershell
.\scripts\restore-backup.ps1 -Apply -WaitForExit -BackupPath "C:\Users\YOU\.codex\backups\windows-sidebar-recovery-YYYYmmdd-HHMMSS"
```

## Safety Model

- Dry-run is the default.
- Apply mode refuses to run while Codex is open unless `-WaitForExit` or the explicitly risky `-Force` option is used.
- SQLite integrity is checked before any backup or write.
- The database and global state are backed up before repair.
- JSON is written to a temporary file, parsed again, flushed, and atomically replaced.
- Generated project and assignment structures are validated before and after writing.
- Diagnostics show counts and project folder names, not thread IDs, previews, or transcript bodies.

## Why Older Fixes Can Leave Chats Mixed

Recent Codex Desktop builds use explicit project metadata and assignments. Restoring only legacy keys such as `thread-workspace-root-hints`, `saved-project-roots`, or an array-based `sidebar-project-thread-orders` can make the underlying data discoverable without rebuilding the grouping model that the current UI expects.

The current sidebar order stores an object per project:

```json
{
  "project-id": {
    "threadIds": ["thread-id"],
    "sortKey": "updated_at"
  }
}
```

This tool rebuilds that format and the related project registry together.

## Limitations

- If custom project labels, icons, colors, or manual order were erased, they cannot always be reconstructed exactly. Folder names and latest activity are used as safe defaults.
- A project whose original folder no longer exists can still be grouped, but opening new work in that project may require restoring or reselecting the folder.
- Projectless chats can only be preserved when their IDs remain in the local global-state file.
- Database corruption is outside this tool's scope. Stop if the integrity check is not `ok`.

## Documentation

- [Detailed recovery guide](docs/recovery-guide.md)
- [How the repair works](docs/how-it-works.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Publishing this repository](docs/publishing-guide.md)
- [Security policy](SECURITY.md)

## Testing

The tests use a synthetic SQLite database and fake project paths. They contain no private Codex data.

```powershell
python -m unittest discover -s tests -v
```

## Credits

The dry-run and backup-first recovery approach was inspired by [Donkodio/codex-desktop-sidebar-recovery](https://github.com/Donkodio/codex-desktop-sidebar-recovery). This repository adds a Windows-native wrapper and recovery for the newer explicit project-assignment schema. See [NOTICE.md](NOTICE.md).

## License

[MIT](LICENSE)
