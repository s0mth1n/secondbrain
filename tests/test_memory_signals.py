"""Tests for research-grounded retrieval/memory signals.

Covers:
- conflicts.py: truth-state and contradiction audit (supersession cycles,
  dangling supersessions, superseded-without-successor, unreconciled
  contradictions, duplicate active titles).
- search-fts.sh temporal scoring: stale notes down-ranked, recency boost,
  --no-temporal restore.
- heat telemetry: search logs accesses; heat.py reports hot and cold notes.
"""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EXECUTION_DIR = REPO_ROOT / "execution"


class TempVaultMixin:
    """Build a minimal vault: execution copies + indexed brain notes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name)
        self.execution = self.vault / "execution"
        self.execution.mkdir()
        for name in (
            "indexer.py", "search-fts.sh", "conflicts.py", "heat.py",
            "edge-vocab.txt",
        ):
            shutil.copy2(EXECUTION_DIR / name, self.execution / name)
        (self.vault / "brain" / "lessons").mkdir(parents=True)
        (self.vault / "brain" / "decisions").mkdir(parents=True)
        (self.vault / "INDEX.md").write_text("# Index\n")

    def tearDown(self):
        self.tmp.cleanup()

    def write_note(self, rel, content):
        path = self.vault / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def rebuild(self):
        env = {**os.environ, "SECOND_BRAIN_DIR": str(self.vault)}
        result = subprocess.run(
            [sys.executable, str(self.execution / "indexer.py"), "--rebuild", str(self.vault)],
            text=True, capture_output=True, env=env, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def run_tool(self, script, *args):
        env = {**os.environ, "SECOND_BRAIN_DIR": str(self.vault)}
        return subprocess.run(
            [sys.executable, str(self.execution / script), "--vault", str(self.vault), *args],
            text=True, capture_output=True, env=env, check=False,
        )

    def search(self, *args):
        env = {**os.environ, "SECOND_BRAIN_DIR": str(self.vault)}
        return subprocess.run(
            ["bash", str(self.execution / "search-fts.sh"), *args],
            text=True, capture_output=True, env=env, check=False,
        )


class ConflictAuditTests(TempVaultMixin, unittest.TestCase):
    def test_clean_vault_passes(self):
        self.write_note("brain/lessons/a.md", """---
type: LessonRecord
title: "Alpha Lesson"
wiki_key: alpha-lesson
truth_state: active
---
# Alpha Lesson
Body about alpha.
""")
        self.rebuild()
        result = self.run_tool("conflicts.py")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("[OK]", result.stdout)

    def test_supersession_cycle_is_error(self):
        self.write_note("brain/decisions/a.md", """---
type: DecisionRecord
title: "Decision A"
wiki_key: decision-a
truth_state: active
links:
  - target: decision-b
    rel: supersedes
---
# Decision A
""")
        self.write_note("brain/decisions/b.md", """---
type: DecisionRecord
title: "Decision B"
wiki_key: decision-b
truth_state: active
links:
  - target: decision-a
    rel: supersedes
---
# Decision B
""")
        self.rebuild()
        result = self.run_tool("conflicts.py")
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("cycle", result.stdout)

    def test_dangling_supersession_warns(self):
        self.write_note("brain/decisions/new.md", """---
type: DecisionRecord
title: "New Way"
wiki_key: new-way
truth_state: active
links:
  - target: old-way
    rel: supersedes
---
# New Way
""")
        self.write_note("brain/decisions/old.md", """---
type: DecisionRecord
title: "Old Way"
wiki_key: old-way
truth_state: active
---
# Old Way
""")
        self.rebuild()
        result = self.run_tool("conflicts.py", "--json")
        self.assertEqual(result.returncode, 1, result.stdout)
        report = json.loads(result.stdout)
        self.assertTrue(any("still marked" in w for w in report["warnings"]))

    def test_superseded_without_successor_warns(self):
        self.write_note("brain/decisions/old.md", """---
type: DecisionRecord
title: "Abandoned Way"
wiki_key: abandoned-way
truth_state: superseded
---
# Abandoned Way
""")
        self.rebuild()
        result = self.run_tool("conflicts.py")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("no supersedes/superseded_by edge", result.stdout)

    def test_unreconciled_contradiction_warns(self):
        self.write_note("brain/lessons/x.md", """---
type: LessonRecord
title: "Claim X"
wiki_key: claim-x
truth_state: active
links:
  - target: claim-y
    rel: contradicts
---
# Claim X
""")
        self.write_note("brain/lessons/y.md", """---
type: LessonRecord
title: "Claim Y"
wiki_key: claim-y
truth_state: active
---
# Claim Y
""")
        self.rebuild()
        result = self.run_tool("conflicts.py")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("unreconciled contradiction", result.stdout)

    def test_contradiction_with_superseded_side_is_reconciled(self):
        self.write_note("brain/lessons/x.md", """---
type: LessonRecord
title: "Claim X"
wiki_key: claim-x
truth_state: active
links:
  - target: claim-y
    rel: contradicts
---
# Claim X
""")
        self.write_note("brain/lessons/y.md", """---
type: LessonRecord
title: "Claim Y"
wiki_key: claim-y
truth_state: superseded
links:
  - target: claim-x
    rel: superseded_by
---
# Claim Y
""")
        self.rebuild()
        result = self.run_tool("conflicts.py")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_duplicate_active_titles_warn(self):
        self.write_note("brain/lessons/dup-a.md", """---
type: LessonRecord
title: "Same Finding"
wiki_key: dup-a
truth_state: active
---
# Same Finding
First copy.
""")
        self.write_note("brain/decisions/dup-b.md", """---
type: DecisionRecord
title: "Same Finding"
wiki_key: dup-b
truth_state: current
---
# Same Finding
Second copy.
""")
        self.rebuild()
        result = self.run_tool("conflicts.py")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("duplicate active title", result.stdout)

    def test_missing_db_warns_and_exits_1(self):
        result = self.run_tool("conflicts.py")
        self.assertEqual(result.returncode, 1)
        self.assertIn("graph database missing", result.stdout)


class TemporalSearchTests(TempVaultMixin, unittest.TestCase):
    """Notes past stale_after must sink below equally-matched fresh notes."""

    def _build_pair(self):
        body = "The postgres vacuum freeze diagnosis for i915 hangs."
        self.write_note("brain/lessons/fresh.md", f"""---
type: LessonRecord
title: "Fresh Vacuum Fix"
wiki_key: fresh-vacuum-fix
truth_state: active
stale_after: 2099-01-01T00:00:00Z
---
# Fresh Vacuum Fix
{body}
""")
        self.write_note("brain/lessons/stale.md", f"""---
type: LessonRecord
title: "Stale Vacuum Fix"
wiki_key: stale-vacuum-fix
truth_state: active
stale_after: 2020-01-01T00:00:00Z
---
# Stale Vacuum Fix
{body}
""")
        self.rebuild()

    def test_stale_note_ranked_below_fresh_and_flagged(self):
        self._build_pair()
        result = self.search("postgres", "vacuum", "freeze", "--limit", "5", "--format", "json", "--no-log", "--temporal")
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = json.loads(result.stdout)
        paths = [r["path"] for r in rows]
        self.assertEqual(paths[0], "brain/lessons/fresh.md")
        stale_row = next(r for r in rows if r["path"] == "brain/lessons/stale.md")
        self.assertTrue(stale_row["stale"])

    def test_no_temporal_restores_pure_bm25_order(self):
        self._build_pair()
        result = self.search(
            "postgres", "vacuum", "freeze", "--limit", "5", "--format", "json",
            "--no-log", "--no-temporal",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = json.loads(result.stdout)
        # Identical bodies: pure BM25 ties, path tiebreak puts fresh first
        # alphabetically; the stale flag must not reorder under --no-temporal.
        self.assertEqual(rows[0]["path"], "brain/lessons/fresh.md")
        self.assertEqual(rows[1]["path"], "brain/lessons/stale.md")


class HeatTelemetryTests(TempVaultMixin, unittest.TestCase):
    def test_search_logs_hits_and_heat_reports_them(self):
        self.write_note("brain/lessons/wal.md", """---
type: LessonRecord
title: "WAL Locking"
wiki_key: wal-locking
truth_state: active
---
# WAL Locking
Enabling WAL reduced lock contention on sqlite.
""")
        self.write_note("brain/lessons/unused.md", """---
type: LessonRecord
title: "Untouched Note"
wiki_key: untouched-note
truth_state: active
---
# Untouched Note
Nothing references zzzqx.
""")
        self.rebuild()
        result = self.search("wal", "lock", "--limit", "5", "--format", "json", "--log-access")
        self.assertEqual(result.returncode, 0, result.stderr)

        db = self.vault / ".secondbrain" / "vault.fts5.db"
        conn = sqlite3.connect(db)
        rows = conn.execute("SELECT path, query FROM access_log").fetchall()
        conn.close()
        self.assertTrue(any(r[0] == "brain/lessons/wal.md" for r in rows), rows)
        self.assertTrue(all(r[1] is None for r in rows), "query text must not be stored")

        report = self.run_tool("heat.py", "--json", "--days", "30")
        self.assertEqual(report.returncode, 0, report.stderr)
        data = json.loads(report.stdout)
        self.assertIn("brain/lessons/wal.md", [h["path"] for h in data["hot"]])
        self.assertIn("brain/lessons/unused.md", [c["path"] for c in data["cold"]])

    def test_no_log_skips_telemetry(self):
        self.write_note("brain/lessons/wal.md", """---
type: LessonRecord
title: "WAL Locking"
wiki_key: wal-locking
truth_state: active
---
# WAL Locking
WAL details here.
""")
        self.rebuild()
        result = self.search("wal", "--limit", "5", "--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        db = self.vault / ".secondbrain" / "vault.fts5.db"
        conn = sqlite3.connect(db)
        exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='access_log'"
        ).fetchone()
        conn.close()
        self.assertIsNone(exists)

    def test_default_search_does_not_change_existing_database(self):
        self.write_note("brain/lessons/wal.md", "# WAL\nSQLite WAL details.")
        self.rebuild()
        db = self.vault / ".secondbrain" / "vault.fts5.db"
        before = db.read_bytes()
        result = self.search("wal", "--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(before, db.read_bytes())
        self.assertFalse(Path(str(db) + "-wal").exists())

    def test_heat_without_logging_is_read_only(self):
        self.write_note("brain/lessons/wal.md", "# WAL\nSQLite WAL details.")
        self.rebuild()
        db = self.vault / ".secondbrain" / "vault.fts5.db"
        before = db.read_bytes()
        result = self.run_tool("heat.py", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(before, db.read_bytes())
        self.assertEqual(json.loads(result.stdout)["searches_in_window"], 0)

    def test_heat_without_db_fails_cleanly(self):
        result = self.run_tool("heat.py")
        self.assertEqual(result.returncode, 1)
        self.assertIn("graph database missing", result.stderr)


class CiConflictGateTests(unittest.TestCase):
    """ci-validate check 8c must surface conflicts as warnings, not silence."""

    VAULT = Path(__file__).resolve().parent.parent

    def test_ci_reports_dangling_supersession(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(
                self.VAULT / "execution", root / "execution",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            (root / "brain" / "decisions").mkdir(parents=True)
            (root / "brain" / "decisions" / "new.md").write_text("""---
type: DecisionRecord
title: "New Way"
wiki_key: new-way
truth_state: active
links:
  - target: old-way
    rel: supersedes
---
# New Way
See [[old-way]].
""")
            (root / "brain" / "decisions" / "old.md").write_text("""---
type: DecisionRecord
title: "Old Way"
wiki_key: old-way
truth_state: active
---
# Old Way
See [[new-way]].
""")
            env = {**os.environ, "SECOND_BRAIN_DIR": str(root),
                   "SB_GRAPH_HEALTH_PY": sys.executable}
            build = subprocess.run(
                [sys.executable, str(root / "execution" / "indexer.py"), "--rebuild", str(root)],
                text=True, capture_output=True, env=env, check=False,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            result = subprocess.run(
                ["bash", str(root / "execution" / "ci-validate.sh")],
                cwd=root, text=True, capture_output=True, env=env, check=False,
            )
            self.assertNotEqual(result.returncode, 0, "8c finding must not pass silently")
            self.assertIn("Truth-State", result.stdout)
            self.assertIn("still marked", result.stdout)


if __name__ == "__main__":
    unittest.main()
