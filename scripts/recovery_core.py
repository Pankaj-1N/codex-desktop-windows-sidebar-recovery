#!/usr/bin/env python3
"""Repair Codex Desktop's Windows sidebar and project registry."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


PROJECT_NAMESPACE = uuid.UUID("e45234f5-766a-48f1-92d7-b481abf219fe")
STALE_LEGACY_KEYS = (
    "active-project-roots",
    "saved-project-roots",
    "sidebar-chat-thread-order",
)
PROJECT_SIDEBAR_PREFERENCES_KEY = "flat-project-sidebar-preferences-v1"


def normalize_windows_path(value: str | None) -> str:
    if not value:
        return ""
    if value.startswith("\\\\?\\UNC\\"):
        value = "\\\\" + value[8:]
    elif value.startswith("\\\\?\\"):
        value = value[4:]
    return os.path.normpath(value)


def path_key(value: str) -> str:
    return normalize_windows_path(value).replace("/", "\\").rstrip("\\").casefold()


def is_codex_worktree(value: str) -> bool:
    return "\\.codex\\worktrees\\" in normalize_windows_path(value).replace("/", "\\").casefold()


def project_name(root: str) -> str:
    return Path(root).name or root


def recovered_project_name(root: str) -> str:
    """Return the display name for a recovered project root.

    The sidebar state can retain stale names from a temporary Codex worktree or
    from a previous project registry rebuild. The recovered writable root is the
    authoritative source for the rebuilt project name.
    """
    return project_name(root)


def git_common_root(worktree: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", worktree, "rev-parse", "--path-format=absolute", "--git-common-dir"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (FileNotFoundError, OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    common = normalize_windows_path(result.stdout.strip())
    common_path = Path(common)
    if common_path.name.casefold() == ".git":
        return str(common_path.parent)
    lowered_parts = [part.casefold() for part in common_path.parts]
    if ".git" in lowered_parts:
        index = lowered_parts.index(".git")
        return str(Path(*common_path.parts[:index]))
    return None


def git_file_root(worktree: str) -> str | None:
    dot_git = Path(worktree) / ".git"
    if not dot_git.is_file():
        return None
    try:
        first_line = dot_git.read_text(encoding="utf-8", errors="replace").splitlines()[0]
    except (OSError, IndexError):
        return None
    if not first_line.lower().startswith("gitdir:"):
        return None
    git_dir = Path(first_line.split(":", 1)[1].strip())
    if not git_dir.is_absolute():
        git_dir = (dot_git.parent / git_dir).resolve()
    parts = list(git_dir.parts)
    lowered_parts = [part.casefold() for part in parts]
    if ".git" not in lowered_parts:
        return None
    return str(Path(*parts[: lowered_parts.index(".git")]))


def canonical_root(workspace: str, direct_roots_by_name: dict[str, str]) -> str:
    workspace = normalize_windows_path(workspace)
    if not is_codex_worktree(workspace):
        return workspace
    for resolver in (git_common_root, git_file_root):
        resolved = resolver(workspace)
        if resolved:
            return normalize_windows_path(resolved)
    by_name = direct_roots_by_name.get(project_name(workspace).casefold())
    if by_name:
        return by_name
    common_android_root = Path.home() / "AndroidStudioProjects" / project_name(workspace)
    if common_android_root.exists():
        return str(common_android_root)
    return workspace


def is_service_thread(row: sqlite3.Row) -> bool:
    title = (row["title"] or "").strip().lower()
    return (
        title.startswith("automation:")
        or title.startswith("the following is the codex agent history")
        or (row["thread_source"] or "") == "subagent"
        or row["agent_nickname"] is not None
        or row["agent_role"] is not None
    )


def updated_value(row: sqlite3.Row) -> int:
    return int(row["updated_at_ms"] or (row["updated_at"] or 0) * 1000)


def select_expression(columns: set[str], name: str, default: str = "NULL") -> str:
    return name if name in columns else f"{default} AS {name}"


def load_threads(conn: sqlite3.Connection) -> tuple[int, list[sqlite3.Row]]:
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(threads)")}
    required = {"id", "cwd", "title", "archived"}
    missing = sorted(required - columns)
    if missing:
        raise RuntimeError(f"Unsupported threads table; missing columns: {', '.join(missing)}")
    fields = [
        "id",
        "cwd",
        "title",
        select_expression(columns, "updated_at", "0"),
        select_expression(columns, "updated_at_ms", "0"),
        select_expression(columns, "thread_source", "''"),
        select_expression(columns, "agent_nickname"),
        select_expression(columns, "agent_role"),
        "archived",
    ]
    total = conn.execute("SELECT count(*) FROM threads").fetchone()[0]
    rows = conn.execute(
        f"SELECT {', '.join(fields)} FROM threads WHERE archived=0 "
        "ORDER BY COALESCE(updated_at_ms, updated_at * 1000) DESC, id DESC"
    ).fetchall()
    return total, rows


def load_state(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuntimeError(f"Missing Codex global state: {path}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid Codex global state JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise RuntimeError("Codex global state must be a JSON object")
    return value


def valid_local_projects(value: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(value, dict):
        return {}
    result = {}
    for project_id, project in value.items():
        if not isinstance(project_id, str) or not isinstance(project, dict):
            continue
        if all(key in project for key in ("id", "name", "createdAt", "updatedAt")):
            result[project_id] = project
    return result


def valid_writable_roots(value: Any) -> dict[str, list[dict[str, Any]]]:
    if not isinstance(value, dict):
        return {}
    result = {}
    for project_id, roots in value.items():
        if not isinstance(project_id, str) or not isinstance(roots, list):
            continue
        clean = [
            root
            for root in roots
            if isinstance(root, dict) and root.get("kind") == "local" and isinstance(root.get("path"), str)
        ]
        if clean:
            result[project_id] = clean
    return result


def valid_sidebar_orders(value: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(value, dict):
        return {}
    result = {}
    for project_id, order in value.items():
        if not isinstance(order, dict) or not isinstance(order.get("threadIds"), list):
            continue
        result[project_id] = {
            "threadIds": [thread_id for thread_id in order["threadIds"] if isinstance(thread_id, str)],
            **({"sortKey": order["sortKey"]} if order.get("sortKey") in ("created_at", "updated_at") else {}),
        }
    return result


def force_project_sidebar_mode(state: dict[str, Any]) -> None:
    persisted = state.get("electron-persisted-atom-state")
    if not isinstance(persisted, dict):
        persisted = {}
        state["electron-persisted-atom-state"] = persisted
    persisted[PROJECT_SIDEBAR_PREFERENCES_KEY] = {
        "chatSortMode": "priority",
        "initialized": True,
        "mode": "project",
        "projectSortMode": "priority",
    }


def build_recovery(state: dict[str, Any], real: list[sqlite3.Row]) -> tuple[dict[str, Any], dict[str, Any]]:
    projectless_ids = {
        thread_id
        for thread_id in state.get("projectless-thread-ids", [])
        if isinstance(thread_id, str)
    }
    project_rows = [row for row in real if row["id"] not in projectless_ids and row["cwd"]]
    direct_roots_by_name = {
        project_name(normalize_windows_path(row["cwd"])).casefold(): normalize_windows_path(row["cwd"])
        for row in project_rows
        if not is_codex_worktree(row["cwd"])
    }

    grouped_by_key: dict[str, list[sqlite3.Row]] = defaultdict(list)
    roots_by_key: dict[str, str] = {}
    for row in project_rows:
        root = canonical_root(row["cwd"], direct_roots_by_name)
        key = path_key(root)
        roots_by_key.setdefault(key, root)
        grouped_by_key[key].append(row)

    ordered_keys = sorted(
        grouped_by_key,
        key=lambda key: max(updated_value(row) for row in grouped_by_key[key]),
        reverse=True,
    )
    ordered_roots = [roots_by_key[key] for key in ordered_keys]

    local_projects = valid_local_projects(state.get("local-projects"))
    project_writable_roots = valid_writable_roots(state.get("project-writable-roots"))
    root_to_existing_project: dict[str, str] = {}
    for project_id, roots in project_writable_roots.items():
        for root in roots:
            root_to_existing_project[path_key(root["path"])] = project_id

    project_ids: dict[str, str] = {}
    now_ms = int(time.time() * 1000)
    for root in ordered_roots:
        project_id = root_to_existing_project.get(path_key(root))
        if project_id is None:
            project_id = str(uuid.uuid5(PROJECT_NAMESPACE, path_key(root)))
        project_ids[path_key(root)] = project_id
        existing = local_projects.get(project_id)
        local_projects[project_id] = {
            "id": project_id,
            "name": recovered_project_name(root),
            "createdAt": (existing or {}).get("createdAt", now_ms),
            "updatedAt": now_ms,
        }
        project_writable_roots[project_id] = [{"kind": "local", "path": root}]

    assignments = state.get("thread-project-assignments")
    assignments = dict(assignments) if isinstance(assignments, dict) else {}
    sidebar_orders = valid_sidebar_orders(state.get("sidebar-project-thread-orders"))
    workspace_hints = state.get("thread-workspace-root-hints")
    workspace_hints = dict(workspace_hints) if isinstance(workspace_hints, dict) else {}

    recovered_project_ids = []
    for key in ordered_keys:
        root = roots_by_key[key]
        project_id = project_ids[key]
        recovered_project_ids.append(project_id)
        ordered_rows = sorted(grouped_by_key[key], key=updated_value, reverse=True)
        sidebar_orders[project_id] = {
            "threadIds": [row["id"] for row in ordered_rows],
            "sortKey": "updated_at",
        }
        for row in ordered_rows:
            cwd = normalize_windows_path(row["cwd"])
            assignments[row["id"]] = {
                "projectKind": "local",
                "projectId": project_id,
                "cwd": cwd,
                "pendingCoreUpdate": False,
            }
            workspace_hints[row["id"]] = cwd

    for thread_id in projectless_ids:
        assignments.pop(thread_id, None)
    for row in real:
        if row["id"] in projectless_ids and row["cwd"]:
            workspace_hints[row["id"]] = normalize_windows_path(row["cwd"])

    existing_order = state.get("project-order")
    existing_order = existing_order if isinstance(existing_order, list) else []
    project_order = recovered_project_ids + [
        project_id
        for project_id in existing_order
        if isinstance(project_id, str) and project_id not in recovered_project_ids
    ]

    recovered = dict(state)
    recovered["local-projects"] = local_projects
    recovered["project-writable-roots"] = project_writable_roots
    recovered["thread-project-assignments"] = assignments
    recovered["sidebar-project-thread-orders"] = sidebar_orders
    recovered["thread-workspace-root-hints"] = workspace_hints
    recovered["project-order"] = project_order
    recovered.setdefault("pinned-project-ids", [])
    force_project_sidebar_mode(recovered)
    for key in STALE_LEGACY_KEYS:
        recovered.pop(key, None)

    summary = {
        "projectless_threads": sum(row["id"] in projectless_ids for row in real),
        "assigned_threads": len(project_rows),
        "projects": [
            {
                "name": project_name(roots_by_key[key]),
                "threads": len(grouped_by_key[key]),
                "exists": Path(roots_by_key[key]).exists(),
            }
            for key in ordered_keys
        ],
    }
    return recovered, summary


def validate_recovered_state(state: dict[str, Any], expected_assignments: int) -> None:
    projects = valid_local_projects(state.get("local-projects"))
    roots = valid_writable_roots(state.get("project-writable-roots"))
    assignments = state.get("thread-project-assignments")
    orders = valid_sidebar_orders(state.get("sidebar-project-thread-orders"))
    if not projects:
        raise RuntimeError("Generated project registry is empty")
    if not roots:
        raise RuntimeError("Generated project writable roots are empty")
    if not isinstance(assignments, dict) or len(assignments) < expected_assignments:
        raise RuntimeError("Generated thread project assignments failed validation")
    for assignment in assignments.values():
        if not isinstance(assignment, dict):
            raise RuntimeError("Invalid thread project assignment")
        if assignment.get("projectKind") not in ("local", "remote"):
            raise RuntimeError("Invalid project kind in thread assignment")
        if not isinstance(assignment.get("projectId"), str):
            raise RuntimeError("Missing project id in thread assignment")
    if not orders:
        raise RuntimeError("Generated sidebar project ordering is empty")


def create_backup(
    conn: sqlite3.Connection,
    state_path: Path,
    codex_home: Path,
    summary: dict[str, Any],
) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup_dir = codex_home / "backups" / f"windows-sidebar-recovery-{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=False)
    shutil.copy2(state_path, backup_dir / ".codex-global-state.json")
    backup_conn = sqlite3.connect(backup_dir / "state_5.sqlite")
    try:
        conn.backup(backup_conn)
    finally:
        backup_conn.close()
    session_index_path = codex_home / "session_index.jsonl"
    if session_index_path.is_file():
        shutil.copy2(session_index_path, backup_dir / "session_index.jsonl")
    manifest = {
        "format_version": 1,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "threads_total": summary["threads_total"],
        "threads_active": summary["threads_active"],
        "real_threads_active": summary["real_threads_active"],
        "service_threads_active": summary["service_threads_active"],
        "projects_recoverable": len(summary["projects"]),
    }
    (backup_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return backup_dir


def atomic_write_json(path: Path, value: dict[str, Any]) -> None:
    temp = path.with_suffix(path.suffix + ".windows-recovery.tmp")
    try:
        with temp.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        json.loads(temp.read_text(encoding="utf-8"))
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def session_index_timestamp(row: sqlite3.Row) -> str:
    updated_ms = updated_value(row)
    return datetime.fromtimestamp(updated_ms / 1000, tz=timezone.utc).isoformat().replace("+00:00", "Z")


def repair_session_index(codex_home: Path, real: list[sqlite3.Row]) -> int:
    """Ensure the sidebar's lightweight session index contains active real threads."""
    session_index_path = codex_home / "session_index.jsonl"
    existing_lines = []
    existing_ids: set[str] = set()

    if session_index_path.is_file():
        existing_lines = session_index_path.read_text(encoding="utf-8").splitlines()
        for line in existing_lines:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            thread_id = entry.get("id") if isinstance(entry, dict) else None
            if isinstance(thread_id, str):
                existing_ids.add(thread_id)

    new_lines = []
    for row in sorted(real, key=updated_value):
        thread_id = row["id"]
        if thread_id in existing_ids:
            continue
        new_lines.append(
            json.dumps(
                {
                    "id": thread_id,
                    "thread_name": row["title"] or thread_id,
                    "updated_at": session_index_timestamp(row),
                },
                ensure_ascii=False,
            )
        )

    if not new_lines:
        return 0

    session_index_path.parent.mkdir(parents=True, exist_ok=True)
    temp = session_index_path.with_suffix(session_index_path.suffix + ".windows-recovery.tmp")
    try:
        content_lines = existing_lines + new_lines
        with temp.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(content_lines))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, session_index_path)
    finally:
        temp.unlink(missing_ok=True)
    return len(new_lines)


def apply_pin_options(
    state: dict[str, Any],
    real: list[sqlite3.Row],
    pin_recent: int,
    unpin_all: bool,
) -> None:
    if unpin_all:
        state["pinned-thread-ids"] = []
    elif pin_recent > 0:
        ordered = sorted(real, key=updated_value, reverse=True)
        state["pinned-thread-ids"] = [row["id"] for row in ordered[:pin_recent]]


def recover(
    codex_home: Path,
    apply: bool,
    pin_recent: int = 0,
    unpin_all: bool = False,
) -> dict[str, Any]:
    db_path = codex_home / "state_5.sqlite"
    state_path = codex_home / ".codex-global-state.json"
    if not db_path.is_file():
        raise RuntimeError(f"Missing Codex database: {db_path}")
    if not state_path.is_file():
        raise RuntimeError(f"Missing Codex global state: {state_path}")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"SQLite integrity check failed: {integrity}")
        total, active = load_threads(conn)
        service = [row for row in active if is_service_thread(row)]
        real = [row for row in active if not is_service_thread(row)]
        original_state = load_state(state_path)
        recovered_state, project_summary = build_recovery(original_state, real)
        apply_pin_options(recovered_state, real, pin_recent, unpin_all)

        summary = {
            "mode": "apply" if apply else "dry-run",
            "sqlite_integrity": integrity,
            "threads_total": total,
            "threads_active": len(active),
            "real_threads_active": len(real),
            "service_threads_active": len(service),
            "current_project_assignments": len(original_state.get("thread-project-assignments") or {}),
            "current_local_projects": len(original_state.get("local-projects") or {}),
            "current_pinned_threads": len(original_state.get("pinned-thread-ids") or []),
            **project_summary,
        }
        validate_recovered_state(recovered_state, project_summary["assigned_threads"])
        if not apply:
            return summary

        backup_dir = create_backup(conn, state_path, codex_home, summary)
        atomic_write_json(state_path, recovered_state)
        summary["session_index_entries_added"] = repair_session_index(codex_home, real)
        checked = load_state(state_path)
        validate_recovered_state(checked, project_summary["assigned_threads"])
        summary["backup"] = str(backup_dir)
        summary["pinned_threads_after"] = len(checked.get("pinned-thread-ids") or [])
        return summary
    finally:
        conn.close()


def print_human(summary: dict[str, Any]) -> None:
    print("Codex Desktop Windows Sidebar Recovery")
    print(f"mode: {summary['mode']}")
    print(f"sqlite_integrity: {summary['sqlite_integrity']}")
    print(f"threads_total: {summary['threads_total']}")
    print(f"threads_active: {summary['threads_active']}")
    print(f"real_threads_active: {summary['real_threads_active']}")
    print(f"service_threads_active: {summary['service_threads_active']}")
    print(f"current_local_projects: {summary['current_local_projects']}")
    print(f"current_project_assignments: {summary['current_project_assignments']}")
    print(f"current_pinned_threads: {summary['current_pinned_threads']}")
    print(f"recoverable_projects: {len(summary['projects'])}")
    for project in summary["projects"]:
        missing = " (folder missing)" if not project["exists"] else ""
        print(f"  - {project['name']}: {project['threads']} threads{missing}")
    print(f"projectless_threads_preserved: {summary['projectless_threads']}")
    if summary["mode"] == "dry-run":
        print("result: no changes written")
    else:
        print(f"backup: {summary['backup']}")
        print(f"pinned_threads_after: {summary['pinned_threads_after']}")
        print(f"session_index_entries_added: {summary['session_index_entries_added']}")
        print("result: recovery applied")


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex-home", type=Path, default=Path.home() / ".codex")
    parser.add_argument("--apply", action="store_true", help="Write changes after creating a backup")
    parser.add_argument("--pin-recent", type=int, default=0, metavar="N")
    parser.add_argument("--unpin-all", action="store_true")
    parser.add_argument("--json", action="store_true", dest="json_output")
    args = parser.parse_args(argv)
    if args.pin_recent < 0:
        parser.error("--pin-recent must be zero or greater")
    if args.unpin_all and args.pin_recent:
        parser.error("--unpin-all and --pin-recent cannot be used together")
    return args


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        summary = recover(
            args.codex_home.expanduser(),
            apply=args.apply,
            pin_recent=args.pin_recent,
            unpin_all=args.unpin_all,
        )
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.json_output:
        print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    else:
        print_human(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
