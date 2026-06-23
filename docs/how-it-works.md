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
- `manifest.json` containing sanitized counts only.

Treat the database and global-state backup as private even though the manifest is sanitized.
