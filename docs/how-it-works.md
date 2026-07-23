# How It Works

## The Failure Pattern

The thread database and the desktop sidebar are separate layers. A thread can remain intact in `state_5.sqlite` while the UI loses the state that says:

- which projects exist;
- which writable folder belongs to each project;
- which project owns each thread;
- how project threads are ordered in the sidebar.

That is why `No chats` does not necessarily mean the chats were deleted.

## Current Windows State Model

The repair rebuilds these current global-state keys:

### `local-projects`

A record of project ID to metadata:

```json
{
  "project-id": {
    "id": "project-id",
    "name": "ExampleProject",
    "createdAt": 1710000000000,
    "updatedAt": 1710000000000
  }
}
```

### `project-writable-roots`

```json
{
  "project-id": [
    {
      "kind": "local",
      "path": "C:\\Projects\\ExampleProject"
    }
  ]
}
```

### `thread-project-assignments`

```json
{
  "thread-id": {
    "projectKind": "local",
    "projectId": "project-id",
    "cwd": "C:\\Projects\\ExampleProject",
    "pendingCoreUpdate": false
  }
}
```

### `sidebar-project-thread-orders`

```json
{
  "project-id": {
    "threadIds": ["thread-id-1", "thread-id-2"],
    "sortKey": "updated_at"
  }
}
```

### Sidebar display mode

Newer Codex builds can keep the project data but still render the flat task list if this persisted preference is set to `list`:

```json
{
  "electron-persisted-atom-state": {
    "flat-project-sidebar-preferences-v1": {
      "mode": "project"
    }
  }
}
```

The recovery writes this preference as `project`. Without that layer, the data can be correct on disk while the visible sidebar still looks ungrouped.

### `session_index.jsonl`

The desktop app also keeps a lightweight line-oriented task index. Each line is a JSON object similar to:

```json
{"id":"thread-id","thread_name":"Short task name","updated_at":"2026-07-13T15:39:57Z"}
```

The SQLite thread row and global project assignment are not enough by themselves. If `session_index.jsonl` is missing a thread ID, a recovered project can show as empty or incomplete. The repair adds missing active real threads to this index without reading transcript files.

## Worktree Consolidation

Codex worktrees often appear under a path like:

```text
%USERPROFILE%\.codex\worktrees\abcd\ExampleProject
```

The tool tries, in order, to:

1. ask Git for the common repository directory;
2. parse the worktree `.git` pointer file;
3. match a surviving direct project root with the same folder name;
4. check the common `%USERPROFILE%\AndroidStudioProjects` location;
5. keep the worktree as its own group if no safe parent is found.

It never rewrites Git repositories or worktrees.

Recovered project display names are derived from the canonical recovered root, not stale `local-projects` names. This matters when a temporary worktree or an earlier rebuild carried forward the wrong project label.

## Title-Only Recovery

When project grouping is correct but task names reset to long first prompts, use `scripts/restore-thread-titles.py` instead of rerunning the structural recovery. It compares the live thread IDs with one or more historical `session_index.jsonl` files and updates only:

- `threads.title` in `state_5.sqlite`;
- `thread_name` in the live `session_index.jsonl`.

It creates a `title-only-recovery-*` backup first and leaves tasks without an exact historical title unchanged.


## Thread Classification

The project registry is rebuilt from active, non-service threads. The following are treated as service noise rather than user projects:

- titles beginning with `Automation:`;
- agent-history service threads;
- `subagent` thread sources;
- rows with agent nickname or role metadata.

Service threads are not deleted or archived.

## Project IDs

When no surviving current project matches a folder, the tool creates a deterministic UUID from the normalized folder path. Running the repair again therefore reuses the same recovered project ID instead of producing duplicates.

## Backup Contents

Each apply backup contains:

- `state_5.sqlite` copied through SQLite's backup API;
- `.codex-global-state.json` from before repair;
- `session_index.jsonl` when it exists;
- `manifest.json` containing sanitized counts only.

Treat the database and global-state backup as private even though the manifest is sanitized.
