#!/usr/bin/env python3
"""Restore Codex thread titles from historical session_index.jsonl files.

This is a title-only repair. It updates the SQLite threads.title column and
the live session_index.jsonl thread_name field for thread IDs that have an
exact historical title. It does not change project grouping, transcripts,
archives, pins, or thread assignment metadata.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Iterable


def load_index(path: Path) -> dict[str, dict[str, str]]:
    entries: dict[str, dict[str, str]] = {}
    if not path.is_file():
        raise RuntimeError(f"Historical index does not exist: {path}")
    for line_number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(entry, dict):
            continue
        thread_id = entry.get("id")
        title = entry.get("thread_name") or entry.get("title") or entry.get("name")
        if isinstance(thread_id, str) and isinstance(title, str) and title.strip():
            entries[thread_id] = {
                "title": title.strip(),
                "source": str(path),
                "line": str(line_number),
            }
    return entries


def load_live_index(path: Path) -> tuple[list[str], dict[str, dict[str, object]]]:
    if not path.is_file():
        raise RuntimeError(f"Missing live session index: {path}")
    lines = path.read_text(encoding="utf-8").splitlines()
    entries: dict[str, dict[str, object]] = {}
    for line in lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(entry, dict) and isinstance(entry.get("id"), str):
            entries[entry["id"]] = entry
    return lines, entries


def choose_historical_titles(index_paths: list[Path]) -> tuple[dict[str, dict[str, str]], dict[str, list[dict[str, str]]]]:
    chosen: dict[str, dict[str, str]] = {}
    conflicts: dict[str, list[dict[str, str]]] = {}
    for path in index_paths:
        entries = load_index(path)
        for thread_id, item in entries.items():
            if thread_id not in chosen:
                chosen[thread_id] = item
            elif chosen[thread_id]["title"] != item["title"]:
                conflicts.setdefault(thread_id, [chosen[thread_id]]).append(item)
    return chosen, conflicts


def read_db_titles(db_path: Path) -> dict[str, dict[str, object]]:
    if not db_path.is_file():
        raise RuntimeError(f"Missing Codex database: {db_path}")
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"SQLite integrity check failed: {integrity}")
        return {
            row["id"]: dict(row)
            for row in conn.execute(
                "SELECT id, title, cwd, archived, updated_at, updated_at_ms FROM threads"
            )
        }
    finally:
        conn.close()


def build_title_plan(codex_home: Path, historical_indexes: list[Path]) -> dict[str, object]:
    live_lines, live_index = load_live_index(codex_home / "session_index.jsonl")
    db_rows = read_db_titles(codex_home / "state_5.sqlite")
    historical, conflicts = choose_historical_titles(historical_indexes)

    changes = []
    already_correct = []
    without_history = []
    missing_db = []
    for thread_id, current_index_entry in live_index.items():
        db_row = db_rows.get(thread_id)
        if db_row is None:
            missing_db.append(thread_id)
            continue
        historical_choice = historical.get(thread_id)
        if historical_choice is None:
            without_history.append(
                {
                    "id": thread_id,
                    "current_title": db_row.get("title") or current_index_entry.get("thread_name") or "",
                }
            )
            continue
        recovered_title = historical_choice["title"]
        current_db_title = db_row.get("title") or ""
        current_index_title = str(current_index_entry.get("thread_name") or "")
        if current_db_title == recovered_title and current_index_title == recovered_title:
            already_correct.append(thread_id)
            continue
        changes.append(
            {
                "id": thread_id,
                "current_db_title": current_db_title,
                "current_index_title": current_index_title,
                "recovered_title": recovered_title,
                "source": historical_choice["source"],
                "cwd": db_row.get("cwd") or "",
            }
        )

    duplicates = {
        title: count
        for title, count in Counter(item["recovered_title"] for item in changes).items()
        if count > 1
    }
    return {
        "current_index_entries": len(live_lines),
        "historical_sources": [str(path) for path in historical_indexes],
        "recoverable_title_changes": len(changes),
        "already_correct": len(already_correct),
        "current_threads_without_historical_title": len(without_history),
        "current_index_ids_missing_from_database": missing_db,
        "historical_source_conflicts": conflicts,
        "duplicate_recovered_titles": duplicates,
        "changes": changes,
        "unchanged_without_history": without_history,
    }


def create_backup(codex_home: Path, plan: dict[str, object]) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = codex_home / "backups" / f"title-only-recovery-{stamp}"
    backup.mkdir(parents=True, exist_ok=False)
    shutil.copy2(codex_home / "session_index.jsonl", backup / "session_index.jsonl")
    shutil.copy2(codex_home / ".codex-global-state.json", backup / ".codex-global-state.json")

    source = sqlite3.connect(f"file:{(codex_home / 'state_5.sqlite').as_posix()}?mode=ro", uri=True)
    target = sqlite3.connect(backup / "state_5.sqlite")
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()

    (backup / "title-recovery-plan.json").write_text(
        json.dumps(plan, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    manifest = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "purpose": "Rollback point before exact historical task-title restoration",
        "scope": "titles only",
        "planned_title_changes": plan["recoverable_title_changes"],
        "left_unchanged_without_history": plan["current_threads_without_historical_title"],
        "files": [
            ".codex-global-state.json",
            "state_5.sqlite",
            "session_index.jsonl",
            "title-recovery-plan.json",
        ],
    }
    (backup / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return backup


def apply_titles(codex_home: Path, plan: dict[str, object]) -> dict[str, object]:
    changes = plan["changes"]
    if not isinstance(changes, list):
        raise RuntimeError("Invalid title plan")
    titles = {item["id"]: item["recovered_title"] for item in changes}
    if not titles:
        return {"title_rows_changed": 0, "index_rows_changed": 0}

    db_path = codex_home / "state_5.sqlite"
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        for thread_id, title in titles.items():
            conn.execute("UPDATE threads SET title = ? WHERE id = ?", (title, thread_id))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    index_path = codex_home / "session_index.jsonl"
    original_lines, _ = load_live_index(index_path)
    output_lines = []
    index_rows_changed = 0
    seen_ids: set[str] = set()
    for line in original_lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            output_lines.append(line)
            continue
        thread_id = entry.get("id") if isinstance(entry, dict) else None
        if isinstance(thread_id, str):
            seen_ids.add(thread_id)
        if isinstance(thread_id, str) and thread_id in titles and entry.get("thread_name") != titles[thread_id]:
            entry["thread_name"] = titles[thread_id]
            output_lines.append(json.dumps(entry, ensure_ascii=False))
            index_rows_changed += 1
        else:
            output_lines.append(line)

    missing_index = sorted(set(titles) - seen_ids)
    if missing_index:
        raise RuntimeError(f"Mapped title IDs missing from live session index: {len(missing_index)}")

    temp = index_path.with_suffix(index_path.suffix + ".title-recovery.tmp")
    try:
        with temp.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(output_lines))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, index_path)
    finally:
        temp.unlink(missing_ok=True)

    return {
        "title_rows_changed": len(titles),
        "index_rows_changed": index_rows_changed,
    }


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex-home", type=Path, default=Path.home() / ".codex")
    parser.add_argument(
        "--historical-index",
        type=Path,
        action="append",
        required=True,
        help="Historical session_index.jsonl to use as title authority. Repeat in priority order.",
    )
    parser.add_argument("--apply", action="store_true", help="Write title changes after creating a backup")
    parser.add_argument("--plan-output", type=Path, help="Optional path for the dry-run title plan")
    parser.add_argument("--json", action="store_true", dest="json_output")
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        codex_home = args.codex_home.expanduser()
        historical_indexes = [path.expanduser() for path in args.historical_index]
        plan = build_title_plan(codex_home, historical_indexes)
        if args.plan_output:
            args.plan_output.parent.mkdir(parents=True, exist_ok=True)
            args.plan_output.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        result: dict[str, object] = {
            "mode": "apply" if args.apply else "dry-run",
            "recoverable_title_changes": plan["recoverable_title_changes"],
            "already_correct": plan["already_correct"],
            "left_unchanged_without_history": plan["current_threads_without_historical_title"],
            "conflict_count": len(plan["historical_source_conflicts"]),
        }
        if args.apply:
            backup = create_backup(codex_home, plan)
            result.update(apply_titles(codex_home, plan))
            result["backup"] = str(backup)

        if args.json_output:
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        else:
            print("Codex Thread Title Recovery")
            for key, value in result.items():
                print(f"{key}: {value}")
        return 0
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
