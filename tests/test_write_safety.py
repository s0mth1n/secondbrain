"""Tests for the safe shared write path (store.py) and capture dedup.

Covers: revision hashes, compare-and-swap updates, lock serialization under
concurrent writers, atomic writes, path-escape refusal, same-title hard stop
with force override, advisory similar-content candidates, and the provenance
revision log.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
EXECUTION_DIR = REPO_ROOT / "execution"
sys.path.insert(0, str(EXECUTION_DIR))


class TempVaultMixin:
    """Minimal vault: execution copies needed by store.py + indexed notes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name)
        self.execution = self.vault / "execution"
        self.execution.mkdir()
        for name in ("indexer.py", "search-fts.sh", "dedup.py", "store.py"):
            shutil.copy2(EXECUTION_DIR / name, self.execution / name)
        (self.vault / "brain" / "lessons").mkdir(parents=True)
        (self.vault / "brain" / "decisions").mkdir(parents=True)
        (self.vault / "INDEX.md").write_text("# Index\n")
        os.environ["SECOND_BRAIN_DIR"] = str(self.vault)
        # Import AFTER env is set so module-level vault resolution matches.
        for mod in ("store", "dedup"):
            sys.modules.pop(mod, None)
        import store
        import dedup
        self.store = store
        self.dedup = dedup

    def tearDown(self):
        os.environ.pop("SECOND_BRAIN_DIR", None)
        self.tmp.cleanup()

    def write_note(self, rel, content):
        path = self.vault / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def rebuild(self):
        env = {**os.environ, "SECOND_BRAIN_DIR": str(self.vault)}
        result = subprocess.run(
            [sys.executable, str(self.execution / "indexer.py"), "--rebuild",
             str(self.vault)],
            text=True, capture_output=True, env=env, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


LESSON_A = """---
type: LessonRecord
title: "WAL mode reduced lock contention"
wiki_key: wal-lesson
truth_state: current
---
# WAL mode reduced lock contention
Enabling WAL mode reduced lock contention substantially.
"""


class RevisionTests(TempVaultMixin, unittest.TestCase):
    def test_revision_stable_then_changes_on_write(self):
        self.write_note("brain/lessons/a.md", LESSON_A)
        path = self.vault / "brain" / "lessons" / "a.md"
        rev1 = self.store.note_revision(str(path))
        self.assertEqual(rev1, self.store.note_revision(str(path)))
        path.write_text(LESSON_A + "extra\n")
        self.assertNotEqual(rev1, self.store.note_revision(str(path)))

    def test_read_note_resolves_wiki_key(self):
        self.write_note("brain/lessons/a.md", LESSON_A)
        note = self.store.read_note(str(self.vault), "wal-lesson")
        self.assertEqual(note["path"], "brain/lessons/a.md")
        self.assertIn("WAL mode", note["content"])
        self.assertTrue(note["revision"])

    def test_read_refuses_ambiguous_aliases_with_exact_paths(self):
        self.write_note("brain/lessons/a.md", LESSON_A)
        self.write_note("brain/decisions/b.md", LESSON_A.replace("LessonRecord", "DecisionRecord"))
        for key in ("wal-lesson", "WAL mode reduced lock contention"):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, "ambiguous note") as raised:
                    self.store.read_note(str(self.vault), key)
                self.assertIn("brain/lessons/a.md", str(raised.exception))
                self.assertIn("brain/decisions/b.md", str(raised.exception))
        note = self.store.read_note(str(self.vault), "brain/decisions/b.md")
        self.assertEqual(note["path"], "brain/decisions/b.md")
        self.assertIn("DecisionRecord", note["content"])

    def test_read_refuses_cross_field_and_dated_slug_collisions(self):
        self.write_note("brain/lessons/wal-lesson.md", "# Unrelated note\n")
        self.write_note("brain/decisions/other.md", LESSON_A)
        with self.assertRaisesRegex(ValueError, "ambiguous note"):
            self.store.read_note(str(self.vault), "wal-lesson")
        self.write_note("brain/lessons/2026-11-12-status.md", "# Old status\n")
        self.write_note("brain/decisions/status.md", "# New status\n")
        with self.assertRaisesRegex(ValueError, "ambiguous note"):
            self.store.read_note(str(self.vault), "status")

    def test_read_aliases_only_from_complete_opening_frontmatter(self):
        fixtures = {
            'fenced': '---\ntitle: Real title\n---\n```yaml\nwiki_key: fake-wiki\n```\n',
            'body': '# Note\ntitle: Body title\nwiki_key: body-wiki\n',
            'unclosed': '---\ntitle: Unclosed title\nwiki_key: unclosed-wiki\n',
            'long': '---\ntitle: Long title\n' + ('padding: x\n' * 220) + '---\n',
        }
        for name, text in fixtures.items():
            self.write_note('brain/notes/' + name + '.md', text)
        for alias in ('fake-wiki', 'Body title', 'body-wiki', 'Unclosed title',
                      'unclosed-wiki'):
            with self.subTest(alias=alias):
                with self.assertRaises(FileNotFoundError):
                    self.store.read_note(str(self.vault), alias)
        self.assertEqual(self.store.read_note(str(self.vault), 'Long title')['path'],
                         'brain/notes/long.md')
        self.assertEqual(self.store.read_note(str(self.vault), 'Real title')['path'],
                         'brain/notes/fenced.md')
        self.assertIn('fake-wiki', self.store.read_note(
            str(self.vault), 'brain/notes/fenced.md')['content'])

    def test_read_one_note_matching_multiple_fields_is_not_ambiguous(self):
        self.write_note("brain/lessons/wal-lesson.md", LESSON_A)
        self.assertEqual(self.store.read_note(str(self.vault), "wal-lesson")["path"],
                         "brain/lessons/wal-lesson.md")

    def test_read_revision_matches_snapshot_during_atomic_replace(self):
        rel = "brain/lessons/a.md"
        self.write_note(rel, LESSON_A)
        target = self.vault / rel
        replacement = target.with_suffix(".replacement")
        replacement.write_text(LESSON_A + "New decision after read.\n")
        original_read = self.store._read_regular_note
        snapshots = []

        def read_then_replace(vault, path, limit=-1):
            data = original_read(vault, path, limit)
            if path == rel and not snapshots:
                snapshots.append(data)
                os.replace(replacement, target)
            return data

        # No timing sleeps: replace the note immediately after the byte read.
        with mock.patch.object(self.store, "_read_regular_note", read_then_replace):
            note = self.store.read_note(str(self.vault), rel)
        self.assertEqual(note["content"], LESSON_A)
        self.assertEqual(note["revision"],
                         hashlib.sha256(snapshots[0]).hexdigest()[:16])
        self.assertNotEqual(note["content"], target.read_text())

    def test_read_preserves_universal_newlines_and_raw_byte_revision(self):
        rel = "brain/lessons/a.md"
        raw = "# café\r\nA\rB\n".encode("utf-8")
        (self.vault / rel).write_bytes(raw)
        note = self.store.read_note(str(self.vault), rel)
        self.assertEqual(note["content"], "# café\nA\nB\n")
        self.assertEqual(note["revision"], hashlib.sha256(raw).hexdigest()[:16])


class UpdateCastTests(TempVaultMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.write_note("brain/lessons/a.md", LESSON_A)
        self.rel = "brain/lessons/a.md"

    def test_update_with_correct_revision(self):
        rev = self.store.read_note(str(self.vault), self.rel)["revision"]
        out = self.store.update_note(
            str(self.vault), self.rel, rev, append="Confirmed again on postgres 16.")
        self.assertNotEqual(out["revision"], rev)
        text = (self.vault / self.rel).read_text()
        self.assertIn("Confirmed again on postgres 16.", text)
        self.assertIn("update", text)  # dated append subsection

    def test_update_with_stale_revision_conflicts(self):
        rev = self.store.read_note(str(self.vault), self.rel)["revision"]
        self.store.update_note(str(self.vault), self.rel, rev, append="first writer")
        with self.assertRaises(self.store.WriteConflict) as ctx:
            self.store.update_note(str(self.vault), self.rel, rev, append="stale writer")
        self.assertEqual(ctx.exception.current_revision,
                         self.store.read_note(str(self.vault), self.rel)["revision"])
        text = (self.vault / self.rel).read_text()
        self.assertIn("first writer", text)
        self.assertNotIn("stale writer", text)

    def test_concurrent_writers_exactly_one_wins(self):
        rev = self.store.read_note(str(self.vault), self.rel)["revision"]
        results = {}

        def writer(name):
            try:
                self.store.update_note(
                    str(self.vault), self.rel, rev, append=f"from {name}",
                    actor=name)
                results[name] = "ok"
            except self.store.WriteConflict:
                results[name] = "conflict"

        threads = [threading.Thread(target=writer, args=(f"agent-{i}",))
                   for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(results.values()),
                         ["conflict", "conflict", "conflict", "ok"])
        # The file is one coherent state, never an interleaving.
        text = (self.vault / self.rel).read_text()
        self.assertEqual(text.count("from agent-"), 1)

    def test_full_content_replace_requires_exactly_one_mode(self):
        rev = self.store.read_note(str(self.vault), self.rel)["revision"]
        with self.assertRaises(ValueError):
            self.store.update_note(str(self.vault), self.rel, rev)
        out = self.store.update_note(str(self.vault), self.rel, rev,
                                     content="# Replaced\nNew body.\n")
        self.assertIn("New body.", (self.vault / self.rel).read_text())
        self.assertTrue(out["revision"])

    def test_update_missing_note_raises(self):
        with self.assertRaises(FileNotFoundError):
            self.store.update_note(str(self.vault), "brain/lessons/nope.md",
                                   "", append="x")

    def test_path_escape_refused(self):
        with self.assertRaises(ValueError):
            self.store.update_note(str(self.vault), "../outside.md", "",
                                   append="x")
        # Absolute non-note paths never resolve to vault content.
        with self.assertRaises((ValueError, FileNotFoundError)):
            self.store.read_note(str(self.vault), "/etc/passwd")

    def test_update_upserts_fts_index(self):
        self.rebuild()
        rev = self.store.read_note(str(self.vault), self.rel)["revision"]
        self.store.update_note(str(self.vault), self.rel, rev,
                               append="zqxwv uncommon token")
        env = {**os.environ, "SECOND_BRAIN_DIR": str(self.vault)}
        proc = subprocess.run(
            ["bash", str(self.execution / "search-fts.sh"), "zqxwv",
             "--format", "json"],
            text=True, capture_output=True, env=env, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        hits = json.loads(proc.stdout)
        self.assertTrue(any(h["path"] == self.rel for h in hits))


class CaptureDedupTests(TempVaultMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.write_note("brain/lessons/a.md", LESSON_A)
        self.rebuild()

    def test_same_title_hard_stop(self):
        with self.assertRaises(self.store.DuplicateError) as ctx:
            self.store.create_note(
                str(self.vault), "lesson", "wal-mode-redux",
                title="WAL mode reduced lock contention",
                body="A different phrasing of the same lesson.")
        self.assertEqual(ctx.exception.candidates[0]["reason"], "same-title")

    def test_force_overrides_hard_stop(self):
        out = self.store.create_note(
            str(self.vault), "lesson", "wal-mode-redux",
            title="WAL mode reduced lock contention",
            body="Deliberate second note.", force=True)
        self.assertTrue((self.vault / out["path"]).is_file())

    def test_similar_content_returned_as_advisory(self):
        out = self.store.create_note(
            str(self.vault), "lesson", "sqlite-locking-notes",
            title="SQLite locking behaviour under contention",
            body="Observed lock contention behaviour with WAL.")
        similar_paths = [c["path"] for c in out["duplicates"]]
        self.assertIn("brain/lessons/a.md", similar_paths)

    def test_capture_scaffolds_okf_frontmatter(self):
        out = self.store.create_note(
            str(self.vault), "lesson", "pipefail-lesson",
            title="Always set pipefail", body="Pipes mask exit codes.",
            tags=["bash"], actor="codex", source="mcp")
        text = (self.vault / out["path"]).read_text()
        self.assertIn("type: LessonRecord", text)
        self.assertIn('title: "Always set pipefail"', text)
        self.assertIn("wiki_key: pipefail-lesson", text)
        self.assertIn("truth_state: current", text)
        self.assertIn("  - bash", text)
        self.assertTrue(out["revision"])

    def test_slug_guards(self):
        for bad in ("a/b", "./x", "has space", "a..b", ""):
            with self.assertRaises(ValueError, msg=bad):
                self.store.create_note(str(self.vault), "lesson", bad,
                                       body="x")

    def test_existing_destination_refused(self):
        with self.assertRaises(self.store.DuplicateError):
            self.store.create_note(str(self.vault), "lesson", "a", body="x")


class ProvenanceLogTests(TempVaultMixin, unittest.TestCase):
    def test_create_and_update_logged_with_actor_and_source(self):
        out = self.store.create_note(
            str(self.vault), "lesson", "logged-lesson",
            title="Logged lesson", body="body", actor="codex", source="mcp")
        self.store.update_note(str(self.vault), out["path"], out["revision"],
                               append="more", actor="hermes", source="mcp")
        history = self.store.revision_history(str(self.vault), out["path"])
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["op"], "update")
        self.assertEqual(history[0]["actor"], "hermes")
        self.assertEqual(history[1]["op"], "create")
        self.assertEqual(history[1]["actor"], "codex")
        self.assertEqual(history[1]["source"], "mcp")

    def test_log_survives_index_rebuild(self):
        out = self.store.create_note(
            str(self.vault), "lesson", "rebuild-safe",
            title="Rebuild safe", body="body")
        self.rebuild()
        history = self.store.revision_history(str(self.vault), out["path"])
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["revision"], out["revision"])


if __name__ == "__main__":
    unittest.main()


class EmptyRevisionTests(unittest.TestCase):
    def test_empty_or_missing_expected_revision_is_rejected_not_a_cas_bypass(self):
        import tempfile, store
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "brain", "lessons"))
            out = store.create_note(d, "lesson", "cas-empty", "Cas empty", "body", [], False, "t", "test")
            path = out["path"]
            before = open(os.path.join(d, path), encoding="utf-8").read()
            for bad in ("", None):
                with self.assertRaises(ValueError):
                    store.update_note(d, path, bad, append="sneaky")
            self.assertEqual(open(os.path.join(d, path), encoding="utf-8").read(), before)
