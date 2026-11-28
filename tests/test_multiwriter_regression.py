"""Regression tests for multi-process writer safety, missing-index dedup,
and dangling-link index behavior.

Multi-process (not just threads): each harness launches its own MCP server
process, so the write lock and CAS must hold across real OS processes.

Dangling links: a note may link to a target that does not exist yet. The
index must keep working (search, rebuild) and keep the edge as audit data
for ci-validate check 10, instead of crashing or dropping it silently.
"""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EXECUTION_DIR = REPO_ROOT / "execution"
sys.path.insert(0, str(EXECUTION_DIR))


class MultiProcessVaultMixin:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name)
        self.execution = self.vault / "execution"
        self.execution.mkdir()
        for name in ("indexer.py", "search-fts.sh", "dedup.py", "store.py"):
            shutil.copy2(EXECUTION_DIR / name, self.execution / name)
        (self.vault / "brain" / "lessons").mkdir(parents=True)
        (self.vault / "INDEX.md").write_text("# Index\n")
        self.env = {**os.environ, "SECOND_BRAIN_DIR": str(self.vault)}

    def tearDown(self):
        self.tmp.cleanup()

    def store_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(self.execution / "store.py"), *args],
            text=True, capture_output=True, env=self.env, check=False)

    def rebuild(self):
        return subprocess.run(
            [sys.executable, str(self.execution / "indexer.py"), "--rebuild",
             str(self.vault)],
            text=True, capture_output=True, env=self.env, check=False)

    def search(self, query):
        return subprocess.run(
            ["bash", str(self.execution / "search-fts.sh"), query,
             "--format", "json"],
            text=True, capture_output=True, env=self.env, check=False)

    def write_note(self, rel, content):
        path = self.vault / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def db(self):
        return self.vault / ".secondbrain" / "vault.fts5.db"


class MultiProcessWriterTests(MultiProcessVaultMixin, unittest.TestCase):
    def test_separate_processes_exactly_one_wins(self):
        out = self.store_cli("capture", "lesson", "race-target",
                             "--title", "Race target", "--body", "v1")
        self.assertEqual(out.returncode, 0, out.stderr)
        path = json.loads(out.stdout)["path"]
        rev = json.loads(
            self.store_cli("rev", path).stdout)["revision"]

        # Four independent processes race the same expected revision.
        procs = [
            subprocess.Popen(
                [sys.executable, str(self.execution / "store.py"), "update",
                 path, "--expected-revision", rev,
                 "--append", f"from process {i}", "--actor", f"proc-{i}"],
                text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                env=self.env)
            for i in range(4)
        ]
        results = [p.communicate(timeout=60) for p in procs]
        codes = [p.returncode for p in procs]
        self.assertEqual(sorted(codes), [0, 1, 1, 1],
                         [r[1] for r in results])
        for proc, (stdout, _stderr) in zip(procs, results):
            payload = json.loads(stdout)
            if proc.returncode == 0:
                self.assertIn("revision", payload)
            else:
                self.assertIn("current_revision", payload)
        # Final file is one coherent state written by exactly one process.
        text = (self.vault / path).read_text()
        self.assertEqual(text.count("from process"), 1)

    def test_provenance_records_each_process_actor(self):
        out = self.store_cli("capture", "lesson", "prov-check",
                             "--title", "Prov check", "--body", "b",
                             "--actor", "codex")
        path = json.loads(out.stdout)["path"]
        rev = json.loads(out.stdout)["revision"]
        self.store_cli("update", path, "--expected-revision", rev,
                       "--append", "x", "--actor", "hermes")
        history = json.loads(self.store_cli("log", path).stdout)
        self.assertEqual([h["actor"] for h in history], ["hermes", "codex"])


class LegacyWriterCoordinationTests(MultiProcessVaultMixin, unittest.TestCase):
    """new-note.sh (sb note/learn) and write_concept.sh take the same lock
    as store.py, so legacy and MCP write paths cannot interleave."""

    def setUp(self):
        super().setUp()
        for name in ("new-note.sh", "write_concept.sh", "build-fts.sh",
                     "compile-index.py"):
            shutil.copy2(EXECUTION_DIR / name, self.execution / name)

    def test_new_note_blocks_while_store_holds_lock(self):
        import fcntl
        # Exercise lock coordination in a real Git vault, not the old
        # non-repository false-success/staged-deferral path.
        (self.vault / ".gitignore").write_text('.secondbrain/\n')
        for args in (["init", "-q"], ["config", "user.name", "Synthetic"],
                     ["config", "user.email", "synthetic@example.invalid"],
                     ["add", "."], ["commit", "-qm", "fixture"]):
            subprocess.run(["git", "-C", str(self.vault), *args],
                           env=self.env, check=True, capture_output=True)
        lock_dir = self.vault / ".secondbrain"
        lock_dir.mkdir(exist_ok=True)
        fd = os.open(str(lock_dir / "write.lock"), os.O_CREAT | os.O_RDWR)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            proc = subprocess.Popen(
                ["bash", str(self.execution / "new-note.sh"), "lesson",
                 "blocked-note", "--body", "waits for lock"],
                text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                env=self.env)
            proc.poll()
            # Give it ample time: it must NOT complete while the lock is held.
            try:
                proc.wait(timeout=2)
                self.fail("new-note.sh completed while store.py held the "
                          "write lock - legacy writer is not coordinating")
            except subprocess.TimeoutExpired:
                pass
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
        out, err = proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 0, err)
        self.assertTrue(list((self.vault / "brain" / "lessons").glob(
            "*-blocked-note.md")))


class MissingIndexDedupTests(MultiProcessVaultMixin, unittest.TestCase):
    def test_capture_builds_missing_index_before_dedup(self):
        # First capture into a vault with no index at all.
        out1 = self.store_cli("capture", "lesson", "first-note",
                              "--title", "Unique first note", "--body", "b")
        self.assertEqual(out1.returncode, 0, out1.stderr)
        self.assertTrue(self.db().is_file(), "capture must build the index")
        # Second capture with the same title must hard-stop via the index.
        out2 = self.store_cli("capture", "lesson", "second-note",
                              "--title", "Unique first note", "--body", "b2")
        self.assertEqual(out2.returncode, 1)
        payload = json.loads(out2.stdout)
        self.assertEqual(payload["candidates"][0]["reason"], "same-title")

    def test_dedup_falls_back_to_filesystem_scan_without_index(self):
        # An existing note on disk but a deleted index: hard detection must
        # still fire (filesystem scan), not silently pass.
        self.write_note("brain/lessons/existing.md", """---
type: LessonRecord
title: "Filesystem only title"
wiki_key: fs-only
truth_state: current
---
# Filesystem only title
Body.
""")
        # Make rebuild impossible so ONLY the filesystem fallback can work.
        # The stub stays importable because store.py imports indexer lazily
        # for slug resolution; it only fails when run as a script.
        (self.execution / "indexer.py").write_text(
            "import sys\nif __name__ == '__main__':\n    sys.exit(1)\n")
        out = self.store_cli("capture", "lesson", "another-note",
                             "--title", "Filesystem only title", "--body", "b")
        self.assertEqual(out.returncode, 1)
        payload = json.loads(out.stdout)
        self.assertEqual(payload["candidates"][0]["reason"], "same-title")
        self.assertEqual(payload["candidates"][0]["path"],
                         "brain/lessons/existing.md")


class DanglingLinkIndexTests(MultiProcessVaultMixin, unittest.TestCase):
    """Link-target edge cases for the indexer.

    Two distinct classes, with different intended behavior:
    - Link to a target file that EXISTS but is not indexed yet (e.g. the
      first upsert into a fresh DB, or walk order): the edge must be kept
      and the upsert must not crash (this was the pre-existing FK crash).
    - Link to a target file that does NOT exist: the parser deliberately
      drops it (indexer.py: 'must not become phantom nodes or broken graph
      edges'); the note must still index and search normally, and
      validate-wikilinks (ci-validate check 1) owns reporting the bad link.
    """

    LINK_TO_UNINDEXED = """---
type: LessonRecord
title: "Links to an unindexed target"
wiki_key: unindexed-target-source
truth_state: current
---
# Links to an unindexed target
See [[INDEX]] for the map.
"""

    LINK_TO_MISSING = """---
type: LessonRecord
title: "Links to a missing note"
wiki_key: dangling-source
truth_state: current
links:
  - target: brain/notes/does-not-exist-yet.md
    rel: informs
---
# Links to a missing note
See [[brain/notes/does-not-exist-yet.md]] for background.
"""

    def edge_rows(self):
        conn = sqlite3.connect(f"file:{self.db()}?mode=ro", uri=True)
        try:
            return conn.execute(
                "SELECT source_path, target_path FROM edges").fetchall()
        finally:
            conn.close()

    def test_upsert_linking_to_unindexed_target_keeps_edge_and_searches(self):
        # Fresh DB, INDEX.md exists on disk but is not indexed yet: this
        # exact case used to die with a FOREIGN KEY constraint failure.
        self.write_note("brain/lessons/linker.md", self.LINK_TO_UNINDEXED)
        proc = subprocess.run(
            [sys.executable, str(self.execution / "indexer.py"), "--upsert",
             str(self.vault / "brain" / "lessons" / "linker.md")],
            text=True, capture_output=True, env=self.env, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(("brain/lessons/linker.md", "INDEX.md"),
                      self.edge_rows())
        found = self.search("unindexed target")
        self.assertEqual(found.returncode, 0, found.stderr)
        self.assertTrue(any(h["path"] == "brain/lessons/linker.md"
                            for h in json.loads(found.stdout)))
        # After a full rebuild both endpoints are nodes: no unresolved edge.
        self.assertEqual(self.rebuild().returncode, 0)
        conn = sqlite3.connect(f"file:{self.db()}?mode=ro", uri=True)
        try:
            unresolved = conn.execute(
                "SELECT count(*) FROM edges "
                "WHERE target_path NOT IN (SELECT path FROM nodes) "
                "OR source_path NOT IN (SELECT path FROM nodes)").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(unresolved, 0)

    def test_rebuild_in_any_walk_order_keeps_cross_links(self):
        # Two notes linking to each other: neither endpoint is indexed when
        # the other is parsed, depending on walk order. Both edges survive.
        self.write_note("brain/lessons/link-a.md", self.LINK_TO_UNINDEXED.replace(
            "unindexed-target-source", "link-a").replace("[[INDEX]]", "[[link-b]]"))
        self.write_note("brain/lessons/link-b.md", self.LINK_TO_UNINDEXED.replace(
            "unindexed-target-source", "link-b").replace("[[INDEX]]", "[[link-a]]"))
        self.assertEqual(self.rebuild().returncode, 0)
        rows = self.edge_rows()
        self.assertIn(("brain/lessons/link-a.md", "brain/lessons/link-b.md"), rows)
        self.assertIn(("brain/lessons/link-b.md", "brain/lessons/link-a.md"), rows)

    def test_link_to_nonexistent_file_dropped_but_note_searchable(self):
        self.write_note("brain/lessons/dangling.md", self.LINK_TO_MISSING)
        proc = self.rebuild()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        # Edge dropped by design (no phantom graph nodes) ...
        self.assertNotIn(("brain/lessons/dangling.md",
                          "brain/notes/does-not-exist-yet.md"),
                         self.edge_rows())
        # ... but the note itself indexes and searches normally.
        found = self.search("missing note")
        self.assertEqual(found.returncode, 0, found.stderr)
        self.assertTrue(any(h["path"] == "brain/lessons/dangling.md"
                            for h in json.loads(found.stdout)))


if __name__ == "__main__":
    unittest.main()
