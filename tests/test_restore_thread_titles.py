import importlib.util
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "restore-thread-titles.py"
spec = importlib.util.spec_from_file_location("restore_thread_titles", SCRIPT)
restore_thread_titles = importlib.util.module_from_spec(spec)
assert spec and spec.loader
sys.modules["restore_thread_titles"] = restore_thread_titles
spec.loader.exec_module(restore_thread_titles)


class RestoreThreadTitlesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.codex_home = Path(self.temp.name) / ".codex"
        self.codex_home.mkdir()
        (self.codex_home / "backups").mkdir()
        self.db_path = self.codex_home / "state_5.sqlite"
        self.index_path = self.codex_home / "session_index.jsonl"
        self.state_path = self.codex_home / ".codex-global-state.json"
        self.historical_index = Path(self.temp.name) / "historical-session_index.jsonl"
        self._create_database()
        self.state_path.write_text("{}\n", encoding="utf-8")
        self.index_path.write_text(
            "\n".join(
                [
                    json.dumps({"id": "thread-a", "thread_name": "long first prompt", "updated_at": "2026-01-01T00:00:01Z"}),
                    json.dumps({"id": "thread-b", "thread_name": "new task", "updated_at": "2026-01-01T00:00:02Z"}),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        self.historical_index.write_text(
            json.dumps({"id": "thread-a", "thread_name": "Recovered concise title", "updated_at": "2025-12-31T00:00:00Z"})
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
                title TEXT,
                cwd TEXT,
                archived INTEGER NOT NULL DEFAULT 0,
                updated_at INTEGER,
                updated_at_ms INTEGER
            );
            """
        )
        conn.executemany(
            "INSERT INTO threads VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("thread-a", "long first prompt", r"C:\Project", 0, 1, 1000),
                ("thread-b", "new task", r"C:\Project", 0, 2, 2000),
            ],
        )
        conn.commit()
        conn.close()

    def test_dry_run_builds_title_plan_without_writing(self):
        plan = restore_thread_titles.build_title_plan(self.codex_home, [self.historical_index])
        self.assertEqual(plan["recoverable_title_changes"], 1)
        self.assertEqual(plan["current_threads_without_historical_title"], 1)

        conn = sqlite3.connect(self.db_path)
        try:
            title = conn.execute("SELECT title FROM threads WHERE id='thread-a'").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(title, "long first prompt")

    def test_apply_updates_sqlite_and_session_index_only(self):
        plan = restore_thread_titles.build_title_plan(self.codex_home, [self.historical_index])
        backup = restore_thread_titles.create_backup(self.codex_home, plan)
        result = restore_thread_titles.apply_titles(self.codex_home, plan)

        self.assertEqual(result["title_rows_changed"], 1)
        self.assertEqual(result["index_rows_changed"], 1)
        self.assertTrue((backup / "state_5.sqlite").is_file())
        self.assertTrue((backup / "session_index.jsonl").is_file())

        conn = sqlite3.connect(self.db_path)
        try:
            rows = dict(conn.execute("SELECT id, title FROM threads").fetchall())
        finally:
            conn.close()
        self.assertEqual(rows["thread-a"], "Recovered concise title")
        self.assertEqual(rows["thread-b"], "new task")

        entries = [json.loads(line) for line in self.index_path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(entries[0]["thread_name"], "Recovered concise title")
        self.assertEqual(entries[1]["thread_name"], "new task")


if __name__ == "__main__":
    unittest.main()
