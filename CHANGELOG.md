# Changelog

## 1.1.0 - 2026-07-23

- Added current Codex Desktop process detection for `ChatGPT.exe` and `codex.exe app-server`.
- Forced recovered sidebars into project mode via `flat-project-sidebar-preferences-v1.mode = "project"`.
- Added `session_index.jsonl` repair so recovered project groups do not render as empty or partially missing.
- Refreshed recovered project names from canonical project roots to avoid stale worktree display names.
- Added title-only recovery from historical `session_index.jsonl` files for cases where task names reset to long first prompts.
- Added regression tests for project-mode forcing, session-index repair, stale worktree-name correction, and title-only recovery.

## 1.0.0 - 2026-06-24

- Added Windows PowerShell entry point with process safety checks.
- Added dry-run SQLite integrity and recoverability diagnostics.
- Added current project-registry and thread-assignment recovery.
- Added worktree-to-parent-project consolidation.
- Added optional recent pinning and mass-pin cleanup.
- Added automatic backups, atomic JSON replacement, and rollback helper.
- Added synthetic Windows tests and GitHub Actions.
- Added privacy-safe issue, security, recovery, and publishing documentation.
