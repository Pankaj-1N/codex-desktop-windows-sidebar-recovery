# Troubleshooting

## `Python 3.10+ with sqlite3 was not found`

Install Python from [python.org](https://www.python.org/downloads/windows/) and enable **Add Python to PATH**, then open a new PowerShell window.

You can also pass an exact interpreter:

```powershell
.\scripts\codex-sidebar-recovery.ps1 -PythonPath "C:\Python312\python.exe"
```

## `Codex Desktop is running`

Use the waiting mode:

```powershell
.\scripts\codex-sidebar-recovery.ps1 -Apply -WaitForExit
```

Then choose **File > Exit** in Codex. Do not reopen it until the PowerShell command finishes.

## SQLite Integrity Is Not `ok`

Stop. Do not apply this repair and do not repeatedly reopen or reinstall Codex. Preserve `%USERPROFILE%\.codex` and contact official support. This project intentionally does not attempt database corruption repair.

## Chats Appear but Are Mixed Under `Pinned`

The visibility workaround succeeded, but grouping is still flattened. Run:

```powershell
.\scripts\codex-sidebar-recovery.ps1 -Apply -WaitForExit -UnpinAll
```

## Projects Appear, but a Worktree Is Separate

Install Git and rerun the dry-run. Git lets the recovery engine resolve a worktree's common repository directory more accurately.

If the original repository folder was deleted, the worktree may correctly remain separate because there is no safe parent to infer.

## A Project Says `(folder missing)`

The chat metadata still references a folder that no longer exists. The history can be grouped, but starting new work from that project may fail until the folder is restored or the project is recreated in Codex.

## The Script Reports Zero Recoverable Projects

Check the other counts:

- If real active threads are also zero, this tool has no metadata to rebuild from.
- If all threads are marked projectless, their project ownership cannot be inferred safely.
- If the database schema is unsupported, open an issue with sanitized column names and version information only.

## Windows Store Codex Paths Look Different

That is normal. Packaged Windows applications may virtualize their application-data paths. The recovery tool works against `%USERPROFILE%\.codex`, where Codex stores its local thread database and global state.

## Reporting a Problem Safely

Use the repository's issue form. Never upload:

- `state_5.sqlite`;
- `.codex-global-state.json`;
- session JSONL files;
- backup directories;
- chat screenshots or previews;
- API keys, tokens, `.env` files, private keys, or credentials;
- private source code or project paths.
