"""Regression tests for two independently reproduced index correctness bugs.

1. Stale in-flight incremental upsert: indexer.upsert_note used to read the
   note file before any SQLite write serialization, so a paused older upsert
   resumed after a successful store.update_note (which had already committed
   the new source and its own fresh index rows) and overwrote the index with
   the old content. Fixed by snapshotting the file, verifying the snapshot
   under BEGIN IMMEDIATE, and retrying on a fresh read.

2. Incremental delete path normalization: `indexer.py --delete` compared the
   literal argument against canonical relative index keys, so an equivalent
   form like './brain/notes/a.md' exited 0 while leaving the removed note
   searchable. Fixed by canonicalizing to the same relative form rebuild
   writes, with containment checks.

Synthetic vaults only; real OS processes, matching the multi-harness shape
where the indexer runs as its own CLI process.
"""

import multiprocessing as mp
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
EXECUTION_DIR = REPO_ROOT / "execution"
sys.path.insert(0, str(EXECUTION_DIR))

import indexer  # noqa: E402
import store  # noqa: E402

OLD_TOKEN = "olduniquetoken"
NEW_TOKEN = "newuniquetoken"


def _delayed_upsert(vault, path, read_done, release):
    """Child process: upsert that pauses after reading/parsing the OLD file,
    before any SQL mutation, until the parent releases the barrier."""
    conn = sqlite3.connect(store.db_path(vault))
    indexer.init_db(conn)
    conn.execute("PRAGMA foreign_keys = OFF")
    original = indexer.parse_note_metadata

    def barrier(raw, rel, slug_map):
        read_done.set()
        assert release.wait(15), "timeout"
        return original(raw, rel, slug_map)

    indexer.parse_note_metadata = barrier
    with conn:
        indexer.upsert_note(conn, path, vault, indexer.build_slug_map(vault))
    conn.close()


class StaleInflightUpsertTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name)
        self.note = self.vault / "brain/notes/a.md"
        self.note.parent.mkdir(parents=True)
        self.note.write_text(f"---\ntitle: Race fixture\n---\n{OLD_TOKEN}\n")
        indexer.rebuild_index(str(self.vault), store.db_path(str(self.vault)))

    def tearDown(self):
        self.tmp.cleanup()

    def test_older_inflight_upsert_does_not_overwrite_newer_index(self):
        read_done, release = mp.Event(), mp.Event()
        worker = mp.Process(
            target=_delayed_upsert,
            args=(str(self.vault), str(self.note), read_done, release))
        worker.start()
        try:
            self.assertTrue(read_done.wait(15), "worker never reached the read barrier")
            result = store.update_note(
                str(self.vault), "brain/notes/a.md",
                store.note_revision(str(self.note)),
                content=f"---\ntitle: Race fixture\n---\n{NEW_TOKEN}\n")
            release.set()
            worker.join(15)
        finally:
            release.set()
            if worker.is_alive():
                worker.terminate()
                worker.join(5)
        self.assertEqual(worker.exitcode, 0)
        self.assertEqual(result["path"], "brain/notes/a.md")

        with sqlite3.connect(store.db_path(str(self.vault))) as conn:
            indexed = conn.execute(
                "SELECT content FROM vault WHERE path=?",
                ("brain/notes/a.md",)).fetchone()[0]
            old_hits = conn.execute(
                "SELECT count(*) FROM vault WHERE vault MATCH ?",
                (OLD_TOKEN,)).fetchone()[0]
            new_hits = conn.execute(
                "SELECT count(*) FROM vault WHERE vault MATCH ?",
                (NEW_TOKEN,)).fetchone()[0]
            node_mtime = conn.execute(
                "SELECT mtime FROM nodes WHERE path=?",
                ("brain/notes/a.md",)).fetchone()[0]
        self.assertEqual(indexed, self.note.read_text(),
                         "stale in-flight upsert overwrote the newer index state")
        self.assertEqual(old_hits, 0)
        self.assertEqual(new_hits, 1)
        self.assertEqual(node_mtime, self.note.stat().st_mtime)


class RetryExhaustionContractTests(unittest.TestCase):
    """A note that keeps changing through every verified attempt must surface
    failure, not be silently skipped: filesystem edits have no owning writer
    whose later upsert would land the fresh content."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name)
        self.note = self.vault / "brain/notes/a.md"
        self.note.parent.mkdir(parents=True)
        self.note.write_text("---\ntitle: Stable\n---\noriginaltoken\n")
        self.db = str(self.vault / ".secondbrain/vault.fts5.db")
        indexer.rebuild_index(str(self.vault), self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def _churn_patch(self):
        """parse_note_metadata that replaces the note on every call, so no
        read snapshot can ever verify."""
        original = indexer.parse_note_metadata
        note = self.note

        def churn(raw, rel, slug_map):
            result = original(raw, rel, slug_map)
            replacement = note.with_suffix(".tmp")
            replacement.write_text(raw + "changed\n")
            os.replace(replacement, note)
            return result

        return mock.patch.object(indexer, "parse_note_metadata",
                                 side_effect=churn)

    def _rows(self):
        with sqlite3.connect(self.db) as conn:
            return conn.execute("SELECT path, content FROM vault").fetchall()

    def test_upsert_note_raises_after_retry_exhaustion(self):
        conn = sqlite3.connect(self.db)
        indexer.init_db(conn)
        with self._churn_patch():
            with self.assertRaises(indexer.StaleSnapshotError):
                with conn:
                    indexer.upsert_note(conn, str(self.note), str(self.vault),
                                        indexer.build_slug_map(str(self.vault)))
        conn.close()
        # Prior committed index state is untouched.
        self.assertEqual(len(self._rows()), 1)
        self.assertIn("originaltoken", self._rows()[0][1])

    def test_rebuild_aborts_and_preserves_prior_tables(self):
        prior = self._rows()
        self.assertEqual(len(prior), 1)
        with self._churn_patch():
            with self.assertRaises(indexer.StaleSnapshotError):
                indexer.rebuild_index(str(self.vault), self.db)
        # Rollback preserved the prior index: same rows, no partial rebuild.
        self.assertEqual(self._rows(), prior)
        with sqlite3.connect(self.db) as conn:
            node_rows = conn.execute(
                "SELECT count(*) FROM nodes").fetchone()[0]
        self.assertEqual(node_rows, 1)

    def test_cli_upsert_exit_code_signals_failure(self):
        # store._fts_upsert falls back to a rebuild only on a nonzero exit.
        driver = self.vault / "churn_driver.py"
        # Call indexer.main() on the SAME module object the churn patch
        # targets; runpy would execute indexer.py as a fresh __main__ and
        # the patch would not apply.
        driver.write_text(f"""
import os, sys
sys.path.insert(0, {str(EXECUTION_DIR)!r})
import indexer
original = indexer.parse_note_metadata
NOTE = {str(self.note)!r}
def churn(raw, rel, slug_map):
    result = original(raw, rel, slug_map)
    with open(NOTE + '.tmp', 'w') as fh:
        fh.write(raw + 'changed\\n')
    os.replace(NOTE + '.tmp', NOTE)
    return result
indexer.parse_note_metadata = churn
sys.argv = ['indexer.py', '--upsert', NOTE, {str(self.vault)!r}]
indexer.main()
""")
        proc = subprocess.run([sys.executable, str(driver)],
                              capture_output=True, text=True, check=False)
        self.assertNotEqual(proc.returncode, 0,
                            "churned upsert must not exit 0")
        self.assertIn("ERROR", proc.stderr)
        # Prior index row still present; no silent skip masquerading as OK.
        self.assertEqual(len(self._rows()), 1)
        self.assertNotIn("[OK]", proc.stdout)


class IncrementalDeletePathTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name)
        notes = self.vault / "brain/notes"
        notes.mkdir(parents=True)
        self.note = notes / "a.md"
        self.note.write_text(
            "---\ntitle: Delete test\n---\ndeleteduniquetoken [[b]]\n")
        (notes / "b.md").write_text("---\ntitle: Keep\n---\nkeepuniquetoken\n")
        self.db = str(self.vault / ".secondbrain/vault.fts5.db")
        indexer.rebuild_index(str(self.vault), self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def _delete_cli(self, path_arg):
        return subprocess.run(
            [sys.executable, str(EXECUTION_DIR / "indexer.py"),
             "--delete", path_arg, str(self.vault)],
            capture_output=True, text=True, check=False)

    def _assert_a_removed(self):
        with sqlite3.connect(self.db) as conn:
            vault_rows = conn.execute(
                "SELECT count(*) FROM vault WHERE vault MATCH 'deleteduniquetoken'"
            ).fetchone()[0]
            node_rows = conn.execute(
                "SELECT count(*) FROM nodes WHERE path='brain/notes/a.md'"
            ).fetchone()[0]
            edge_rows = conn.execute(
                "SELECT count(*) FROM edges WHERE source_path='brain/notes/a.md' "
                "OR target_path='brain/notes/a.md'").fetchone()[0]
            kept = conn.execute(
                "SELECT count(*) FROM vault WHERE vault MATCH 'keepuniquetoken'"
            ).fetchone()[0]
        self.assertEqual(vault_rows, 0, "removed note still searchable")
        self.assertEqual(node_rows, 0, "removed note still in nodes")
        self.assertEqual(edge_rows, 0, "removed note still in edges")
        self.assertEqual(kept, 1, "unrelated note lost")

    def test_delete_normalizes_equivalent_in_vault_paths(self):
        forms = [
            "brain/notes/a.md",                    # canonical
            "./brain/notes/a.md",                  # auditor's reproduction
            "brain/notes/../notes/a.md",           # dot-dot collapse
            str(self.note),                        # absolute in-vault
        ]
        for form in forms:
            with self.subTest(form=form):
                indexer.rebuild_index(str(self.vault), self.db)
                proc = self._delete_cli(form)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("brain/notes/a.md", proc.stdout)
                self.assertNotIn("./brain", proc.stdout)
                self._assert_a_removed()

    def test_delete_rejects_paths_outside_vault(self):
        outside = self.vault.parent / "outside.md"
        outside.write_text("---\ntitle: Outside\n---\noutsidetoken\n")
        for form in ("../outside.md", str(outside), "..", "brain/../../outside.md"):
            with self.subTest(form=form):
                proc = self._delete_cli(form)
                self.assertNotEqual(proc.returncode, 0,
                                    f"unsafe form {form!r} silently accepted")
                with sqlite3.connect(self.db) as conn:
                    kept = conn.execute(
                        "SELECT count(*) FROM vault WHERE vault MATCH 'keepuniquetoken'"
                    ).fetchone()[0]
                self.assertEqual(kept, 1)

    def test_normalize_note_relpath_unit(self):
        vault = str(self.vault)
        self.assertEqual(
            indexer.normalize_note_relpath("./brain/notes/a.md", vault),
            "brain/notes/a.md")
        self.assertIsNone(indexer.normalize_note_relpath("/etc/passwd", vault))
        self.assertIsNone(indexer.normalize_note_relpath("..", vault))
        self.assertIsNone(
            indexer.normalize_note_relpath(".hidden/notes/a.md", vault))


if __name__ == "__main__":
    unittest.main()
