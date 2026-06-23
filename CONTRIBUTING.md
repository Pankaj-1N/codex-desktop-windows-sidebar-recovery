# Contributing

Contributions are welcome when they preserve the backup-first, privacy-first design.

## Rules

- Keep dry-run as the default.
- Never add real Codex databases, global-state files, sessions, chat text, credentials, or private paths as fixtures.
- Use synthetic SQLite rows and generic project names in tests.
- Do not add network uploads, telemetry, or automatic issue submission.
- Treat new state keys as versioned and validate their shape before writing.
- Preserve unrelated valid project metadata whenever possible.

## Development

```powershell
python -m unittest discover -s tests -v
```

Parse the PowerShell scripts:

```powershell
$errors = $null
Get-ChildItem scripts -Filter *.ps1 | ForEach-Object {
  [void][System.Management.Automation.Language.Parser]::ParseFile($_.FullName, [ref]$null, [ref]$errors)
}
$errors
```

Pull requests should explain the affected Codex version, state shape, safety impact, rollback behavior, and synthetic tests added.
