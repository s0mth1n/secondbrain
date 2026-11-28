"""Machine-visible side-effect degradation never asks callers to repeat writes."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
spec = importlib.util.spec_from_file_location('outcome_store', EXEC / 'store.py')
store = importlib.util.module_from_spec(spec); spec.loader.exec_module(store)


class StoreOutcomeTests(unittest.TestCase):
    def seed(self, root):
        note = root / 'brain/notes/seed.md'; note.parent.mkdir(parents=True)
        note.write_text('---\ntitle: Seed\n---\noriginal')
        return note

    def update(self, root, note):
        return store.update_note(str(root), 'brain/notes/seed.md', store.note_revision(str(note)), append='only once')

    def test_actual_missing_corrupt_and_directory_db_outcomes(self):
        for kind in ('missing', 'corrupt', 'directory'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); note = self.seed(root)
                if kind != 'missing':
                    (root / '.secondbrain').mkdir(); db = root / '.secondbrain/vault.fts5.db'
                    if kind == 'corrupt': db.write_bytes(b'CORRUPT')
                    else: db.mkdir()
                with contextlib.redirect_stderr(io.StringIO()): result = self.update(root, note)
                self.assertEqual(result['write_outcome'], {'canonical': 'written', 'revision_log': 'recorded' if kind == 'missing' else 'failed', 'retrieval': 'operation_completed' if kind == 'missing' else 'failed'})
                self.assertEqual(note.read_text().count('only once'), 1)
                if kind == 'corrupt': self.assertEqual(db.read_bytes(), b'CORRUPT')

    def test_real_readonly_sqlite_log_failure_does_not_rollback_note(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); note = self.seed(root); side = root / '.secondbrain'; side.mkdir(); db = side / 'vault.fts5.db'
            with sqlite3.connect(db) as c: c.execute(store.REVISIONS_DDL)
            real = sqlite3.connect
            def readonly(*args, **kwargs): return real(db.as_uri() + '?mode=ro', uri=True)
            with mock.patch.object(store.sqlite3, 'connect', readonly), mock.patch.object(store, '_fts_upsert', return_value=False), contextlib.redirect_stderr(io.StringIO()): result = self.update(root, note)
            self.assertEqual(result['write_outcome']['revision_log'], 'failed')
            self.assertEqual(result['write_outcome']['canonical'], 'written')
            self.assertEqual(note.read_text().count('only once'), 1)
            with real(db) as c: self.assertEqual(c.execute('SELECT count(*) FROM revisions').fetchone()[0], 0)

    def test_upsert_rebuild_and_unknown_helper_outcomes(self):
        for values, expected in (([True], 'operation_completed'), ([False, True], 'operation_completed'), ([False, False], 'failed')):
            with self.subTest(values=values), mock.patch.object(store, '_run_indexer', side_effect=values) as call:
                result = store._fts_upsert('vault', 'note')
                self.assertIs(result, values[-1]); self.assertEqual(call.call_count, len(values))
                self.assertEqual(store._write_outcome(True, result)['retrieval'], expected)
        self.assertEqual(store._write_outcome(None, None), {'canonical': 'written', 'revision_log': 'unverified', 'retrieval': 'unverified'})

    def test_cli_degraded_write_exit_zero_and_stale_retry_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); note = self.seed(root); (root / '.secondbrain').mkdir(); (root / '.secondbrain/vault.fts5.db').write_bytes(b'CORRUPT')
            initial = store.note_revision(str(note))
            cmd = [sys.executable, str(EXEC / 'store.py'), '--vault', temp, 'update', 'brain/notes/seed.md', '--expected-revision', initial, '--append', 'only once']
            proc = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(json.loads(proc.stdout)['write_outcome'], {'canonical': 'written', 'revision_log': 'failed', 'retrieval': 'failed'})
            again = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(again.returncode, 1)
            self.assertEqual(note.read_text().count('only once'), 1)

    def test_conflict_and_duplicate_do_not_start_side_effect_operations(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); note = self.seed(root); before = note.read_bytes()
            with mock.patch.object(store, 'log_revision') as history, mock.patch.object(store, '_fts_upsert') as retrieval:
                with self.assertRaises(store.WriteConflict): store.update_note(temp, 'brain/notes/seed.md', 'stale', append='bad')
                self.assertFalse(history.called); self.assertFalse(retrieval.called)
                with self.assertRaises(store.DuplicateError): store.create_note(temp, 'note', 'seed', title='Seed', body='bad')
                self.assertFalse(history.called); self.assertFalse(retrieval.called)
            self.assertEqual(note.read_bytes(), before)


if __name__ == '__main__': unittest.main()
