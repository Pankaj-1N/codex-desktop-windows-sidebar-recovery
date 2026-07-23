import json
import sqlite3
import sys
import tempfile
import unittest
import uuid
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import recovery_core  # noqa: E402


class RecoveryCoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.codex_home = Path(self.temp.name) / ".codex"
        self.codex_home.mkdir()
        self.db_path = self.codex_home / "state_5.sqlite"
        self.state_path = self.codex_home / ".codex-global-state.json"
        self.session_index_path = self.codex_home / "session_index.jsonl"
        self._create_database()
        self.original_state = {
            "local-projects": {
                str(uuid.uuid5(recovery_core.PROJECT_NAMESPACE, recovery_core.path_key(r"C:\Projects\Alpha"))): {
                    "id": str(uuid.uuid5(recovery_core.PROJECT_NAMESPACE, recovery_core.path_key(r"C:\Projects\Alpha"))),
                    "name": "Alpha stale worktree name",
                    "createdAt": 1,
                    "updatedAt": 1,
                }
            },
            "project-writable-roots": {
                str(uuid.uuid5(recovery_core.PROJECT_NAMESPACE, recovery_core.path_key(r"C:\Projects\Alpha"))): [
                    {"kind": "local", "path": r"C:\Projects\Alpha"}
                ]
            },
            "projectless-thread-ids": ["projectless"],
            "pinned-thread-ids": ["alpha-main", "alpha-worktree", "beta-main"],
            "sidebar-project-thread-orders": {},
            "sidebar-chat-thread-order": ["alpha-main"],
            "saved-project-roots": [r"C:\Projects\Alpha"],
            "thread-workspace-root-hints": {},
        }
        self.state_path.write_text(json.dumps(self.original_state), encoding="utf-8")
        self.session_index_path.write_text(
            json.dumps(
                {
                    "id": "alpha-main",
                    "thread_name": "Alpha chat",
                    "updated_at": "1970-01-01T00:01:40Z",
                }
            )
            + "\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.temp.cleanup()

    def _create_database(self):
        conn = sqlite3.connect(self.db_path)
        conn.executescript(
            """
            CREATE TABLE threads (
                id TEXT PRIMARY KEY,
                cwd TEXT,
                title TEXT,
                updated_at INTEGER,
                updated_at_ms INTEGER,
                thread_source TEXT,
                agent_nickname TEXT,
                agent_role TEXT,
                archived INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        rows = [
            ("alpha-main", r"\\?\C:\Projects\Alpha", "Alpha chat", 100, 100000, "user", None, None, 0),
            (
                "alpha-worktree",
                r"\\?\C:\Users\Test\.codex\worktrees\1234\Alpha",
                "Alpha worktree chat",
                90,
                90000,
                "user",
                None,
                None,
                0,
            ),
            ("beta-main", r"\\?\D:\Projects\Beta", "Beta chat", 80, 80000, "user", None, None, 0),
            (
                "projectless",
                r"\\?\C:\Users\Test\Documents\Codex\2026-01-01\output",
                "General chat",
                70,
                70000,
                "user",
                None,
                None,
                0,
            ),
            ("service", r"\\?\C:\Projects\Alpha", "Worker", 60, 60000, "subagent", None, None, 0),
            ("archived", r"\\?\C:\Projects\Alpha", "Old", 50, 50000, "user", None, None, 1),
        ]
        conn.executemany("INSERT INTO threads VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
        conn.commit()
        conn.close()

    def test_dry_run_does_not_write(self):
        before = self.state_path.read_bytes()
        summary = recovery_core.recover(self.codex_home, apply=False)
        after = self.state_path.read_bytes()
        self.assertEqual(before, after)
        self.assertEqual(summary["sqlite_integrity"], "ok")
        self.assertEqual(summary["assigned_threads"], 3)
        self.assertEqual(summary["projectless_threads"], 1)
        self.assertEqual(len(summary["projects"]), 2)
        self.assertFalse((self.codex_home / "backups").exists())
        self.assertEqual(self.session_index_path.read_text(encoding="utf-8").count("\n"), 1)

    def test_apply_rebuilds_current_project_schema(self):
        summary = recovery_core.recover(self.codex_home, apply=True, unpin_all=True)
        state = json.loads(self.state_path.read_text(encoding="utf-8"))

        self.assertEqual(len(state["local-projects"]), 2)
        self.assertEqual(len(state["thread-project-assignments"]), 3)
        self.assertNotIn("projectless", state["thread-project-assignments"])
        self.assertEqual(state["pinned-thread-ids"], [])
        self.assertNotIn("sidebar-chat-thread-order", state)
        self.assertNotIn("saved-project-roots", state)
        self.assertEqual(
            state["electron-persisted-atom-state"]["flat-project-sidebar-preferences-v1"]["mode"],
            "project",
        )
        alpha_id = str(uuid.uuid5(recovery_core.PROJECT_NAMESPACE, recovery_core.path_key(r"C:\Projects\Alpha")))
        self.assertEqual(state["local-projects"][alpha_id]["name"], "Alpha")

        assignments = state["thread-project-assignments"]
        self.assertEqual(
            assignments["alpha-main"]["projectId"],
            assignments["alpha-worktree"]["projectId"],
        )
        self.assertNotEqual(
            assignments["alpha-main"]["projectId"],
            assignments["beta-main"]["projectId"],
        )
        for order in state["sidebar-project-thread-orders"].values():
            self.assertIsInstance(order, dict)
            self.assertIn("threadIds", order)
            self.assertEqual(order["sortKey"], "updated_at")

        session_entries = [
            json.loads(line)
            for line in self.session_index_path.read_text(encoding="utf-8").splitlines()
        ]
        session_ids = {entry["id"] for entry in session_entries}
        self.assertEqual(
            session_ids,
            {"alpha-main", "alpha-worktree", "beta-main", "projectless"},
        )
        self.assertEqual(summary["session_index_entries_added"], 3)

        backup = Path(summary["backup"])
        self.assertTrue((backup / "state_5.sqlite").is_file())
        self.assertTrue((backup / ".codex-global-state.json").is_file())
        self.assertTrue((backup / "session_index.jsonl").is_file())
        self.assertTrue((backup / "manifest.json").is_file())

    def test_extended_windows_path_normalization(self):
        self.assertEqual(
            recovery_core.normalize_windows_path(r"\\?\C:\Projects\Alpha"),
            r"C:\Projects\Alpha",
        )
        self.assertEqual(
            recovery_core.normalize_windows_path(r"\\?\UNC\server\share\repo"),
            r"\\server\share\repo",
        )


if __name__ == "__main__":
    unittest.main()
