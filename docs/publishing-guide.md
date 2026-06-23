# Publishing Guide

## Recommended Repository Settings

**Repository name**

```text
codex-desktop-windows-sidebar-recovery
```

**Description**

```text
Safe Windows recovery tool for Codex Desktop chats that still exist locally but disappear from the sidebar or lose project grouping after an update.
```

**Visibility**

```text
Public
```

Do not ask GitHub to add a README, `.gitignore`, or license because this local repository already contains them.

**Topics**

```text
codex
codex-desktop
windows
recovery
sidebar
sqlite
powershell
python
```

## Push the Existing Local Repository

Create an empty repository on GitHub, then run:

```powershell
cd D:\codex-desktop-windows-sidebar-recovery
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/codex-desktop-windows-sidebar-recovery.git
git push -u origin main
```

Replace `YOUR_USERNAME` with the GitHub account or organization that owns the repository.

## First Release

Create a release with:

**Tag**

```text
v1.0.0
```

**Title**

```text
Windows sidebar and project-group recovery v1.0.0
```

**Release notes**

```markdown
Initial public release.

- Dry-run diagnosis by default
- Windows PowerShell wrapper
- Recovery for the current `local-projects` and `thread-project-assignments` schema
- Codex worktree consolidation
- Optional cleanup of mass-pinned recovery chats
- Automatic SQLite and global-state backups
- Rollback helper
- Synthetic Windows test suite

This is an unofficial local recovery utility. Do not upload private Codex databases, backups, session files, chat screenshots, tokens, or project data when reporting issues.
```

## Suggested GitHub Announcement

```markdown
Codex Desktop update left your sidebar empty even though the chats still exist locally?

I hit this on Windows and found that restoring the older sidebar hints was not enough: newer builds also need the local project registry, writable roots, explicit thread-to-project assignments, and the current sidebar order format rebuilt together.

I published an unofficial, backup-first Windows recovery tool. It defaults to dry-run, checks SQLite integrity, does not read transcript files, and can also regroup chats that were temporarily mass-pinned.

Repository: https://github.com/YOUR_USERNAME/codex-desktop-windows-sidebar-recovery

Please read the safety guide first. Never share your Codex database, global-state file, session JSONL, backups, tokens, or private chat screenshots.
```

## Suggested Short Post

```text
I made an unofficial Windows recovery tool for a Codex Desktop bug where chats remain in the local database but disappear from the sidebar or lose project grouping after an update. Dry-run by default, backup-first, local-only, with rollback and synthetic tests: https://github.com/YOUR_USERNAME/codex-desktop-windows-sidebar-recovery
```

## Before Publishing

1. Confirm `git status` contains only intended public files.
2. Search for your Windows username, private drive paths, thread IDs, email addresses, tokens, and chat text.
3. Run `python -m unittest discover -s tests -v`.
4. Confirm the GitHub Actions workflow passes.
5. Keep all real backups and diagnostic output outside the repository.
