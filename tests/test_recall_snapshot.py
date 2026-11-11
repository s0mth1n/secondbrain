"""Automatic recall must not deliver an old selected index snapshot as current."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
EXEC = ROOT / 'execution'


class RecallSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.vault = Path(self.tmp.name)
        self.path = self.vault / 'brain/notes/aster.md'
        self.path.parent.mkdir(parents=True)
        self.raw = ('---\ntitle: Aster runtime\ntruth_state: active\n---\n'
                    'Aster runtime synthetic-amber storage selection.\n')
        self.path.write_text(self.raw)
        self.env = {**os.environ, 'SECOND_BRAIN_DIR': str(self.vault)}
        spec = importlib.util.spec_from_file_location('recall_snapshot_harness', EXEC / 'harness.py')
        self.h = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.h)
        self.rebuild()

    def rebuild(self):
        subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(self.vault)],
                       env=self.env, check=True, capture_output=True)

    def search(self, fingerprint=False):
        args = ['bash', str(EXEC / 'search-fts.sh'), 'Aster runtime', '--format', 'json']
        if fingerprint: args.append('--source-fingerprint')
        return json.loads(subprocess.run(args, env=self.env, check=True,
                                        capture_output=True, text=True).stdout)

    def recall(self):
        return self.h.recall(str(self.vault), 'Which Aster runtime storage selection is recorded?')

    def test_changed_selected_snapshot_is_omitted_until_normal_reindex(self):
        self.assertIn('synthetic-amber', self.recall())
        for change in ('body', 'deprecated', 'deleted'):
            with self.subTest(change=change):
                self.path.write_text(self.raw)
                self.rebuild()
                if change == 'body': self.path.write_text(self.raw.replace('amber', 'cobalt'))
                elif change == 'deprecated':
                    self.path.write_text(self.raw.replace('truth_state: active', 'truth_state: deprecated'))
                else: self.path.unlink()
                self.assertEqual(self.recall(), '')
                # Explicit search remains an index snapshot, not silently repaired.
                self.assertIn('synthetic-amber', self.search()[0]['excerpt'])
                if change == 'body':
                    self.rebuild()
                    self.assertIn('synthetic-cobalt', self.recall())

    def test_fingerprint_is_opt_in_and_uses_exact_indexed_unicode_text(self):
        for newline in ('\n', '\r\n', '\r'):
            with self.subTest(newline=repr(newline)):
                text = self.raw + 'Unicode पसंदीदा café.\n'
                self.path.write_bytes(text.replace('\n', newline).encode('utf-8'))
                self.rebuild()
                ordinary = self.search()
                self.assertNotIn('source_fingerprint', ordinary[0])
                selected = self.search(True)
                expected = hashlib.sha256(text.encode('utf-8')).hexdigest()
                self.assertEqual(selected[0]['source_fingerprint'], expected)
                self.assertIn('synthetic-amber', self.recall())
                for row in selected: row.pop('source_fingerprint')
                self.assertEqual(selected, ordinary)

    def test_concurrent_index_update_cannot_pair_old_state_with_new_hash(self):
        scripts = self.vault / 'test-execution'
        scripts.mkdir()
        script = (EXEC / 'search-fts.sh').read_text()
        # Test-only coherent writer exactly between candidate and excerpt reads.
        hook = """if source_fingerprint:
    source = Path(db_path).parent.parent / 'brain/notes/aster.md'
    updated = source.read_text().replace('truth_state: active', 'truth_state: deprecated')
    source.write_text(updated)
    external = sqlite3.connect(db_path)
    external.execute("UPDATE vault SET truth_state='deprecated', content=? WHERE path='brain/notes/aster.md'", (updated,))
    external.commit()
    external.close()
"""
        script = script.replace('# Build delivered excerpts from prose,',
                                hook + '\n# Build delivered excerpts from prose,', 1)
        (scripts / 'search-fts.sh').write_text(script)
        with mock.patch.object(self.h, '_script_dir', scripts):
            self.assertEqual(self.recall(), '')
        self.assertIn('truth_state: deprecated', self.path.read_text())
        self.assertEqual(self.search(True)[0]['truth_state'], 'deprecated')

    def test_unsafe_and_unverifiable_sources_are_omitted_without_index_mutation(self):
        fingerprint = hashlib.sha256(self.raw.encode('utf-8')).hexdigest()
        for kind in ('link', 'fifo', 'oversize', 'bad-utf8', 'directory-link'):
            with self.subTest(kind=kind):
                if self.path.exists() or self.path.is_symlink(): self.path.unlink()
                self.path.write_text(self.raw)
                if kind == 'link':
                    self.path.unlink(); self.path.symlink_to('/dev/null')
                elif kind == 'fifo':
                    self.path.unlink(); os.mkfifo(self.path)
                elif kind == 'oversize': self.path.write_bytes(b'x' * (self.h.RECALL_SOURCE_MAX_BYTES + 1))
                elif kind == 'bad-utf8': self.path.write_bytes(b'\xff')
                else:
                    self.path.unlink(); self.path.parent.rmdir(); self.path.parent.symlink_to('/tmp')
                self.assertEqual(self.recall(), '')
                self.assertFalse(self.h._recall_source_matches(str(self.vault), '../outside.md', fingerprint))
                self.assertFalse(self.h._recall_source_matches(str(self.vault), str(self.path), fingerprint))
                if self.path.parent.is_symlink():
                    self.path.parent.unlink(); self.path.parent.mkdir()
                elif self.path.exists() or self.path.is_symlink(): self.path.unlink()
        self.path.write_text(self.raw)
        self.assertFalse(self.h._recall_source_matches(str(self.vault), 'brain/notes/aster.md', None))
        self.assertFalse(self.h._recall_source_matches(str(self.vault), 'brain/notes/aster.md', 'bad'))
        with sqlite3.connect(self.vault / '.secondbrain/vault.fts5.db') as db:
            self.assertIn('synthetic-amber', db.execute('SELECT content FROM vault').fetchone()[0])


if __name__ == '__main__':
    unittest.main()
