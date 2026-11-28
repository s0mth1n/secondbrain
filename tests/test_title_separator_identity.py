"""Physical-line titles remain complete in index, read and duplicate guards."""
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import indexer
import store
import dedup


class TitleSeparatorIdentityTests(unittest.TestCase):
    separators = ('\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029')

    def test_full_title_and_keylike_continuation_never_become_false_title(self):
        for sep in self.separators:
            for tail in ('omega', 'title: forged'):
                with self.subTest(separator=repr(sep), tail=tail), tempfile.TemporaryDirectory() as tmp:
                    title = 'alpha' + sep + tail
                    raw = '---\ntitle: ' + title + '\n---\nBody'
                    (Path(tmp) / 'note.md').write_text(raw)
                    self.assertEqual(indexer.parse_note_metadata(raw, 'note.md')[0], title)
                    self.assertEqual(store.read_note(tmp, title)['path'], 'note.md')
                    for prefix in ('alpha', 'forged'):
                        with self.assertRaises(FileNotFoundError):
                            store.read_note(tmp, prefix)
                    self.assertEqual([r['path'] for r in dedup._fs_title_scan(tmp, dedup.normalize_title(title))], ['note.md'])

    def test_actual_index_and_capture_guard_share_full_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'brain/notes').mkdir(parents=True)
            title = 'alpha\u2028omega'
            note = root / 'brain/notes/existing.md'
            note.write_text('---\ntitle: ' + title + '\n---\nBody')
            result = subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            db = root / '.secondbrain/vault.fts5.db'
            with sqlite3.connect(db) as conn:
                self.assertEqual(conn.execute('SELECT title FROM nodes').fetchone()[0], title)
            # A caller's ordinary-space spelling has the same normalized
            # title. Existing metadata must not bypass canonical capture guard.
            with self.assertRaises(store.DuplicateError):
                store.create_note(tmp, 'note', 'new', title='alpha omega', body='New')
            self.assertFalse((root / 'brain/notes/new.md').exists())

    def test_last_physical_title_still_wins(self):
        raw = '---\ntitle: Earlier\u2028part\ntitle: Final\u2029part\n---\nBody'
        expected = 'Final\u2029part'
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'note.md').write_text(raw)
            self.assertEqual(indexer.parse_note_metadata(raw, 'note.md')[0], expected)
            self.assertEqual(store.read_note(tmp, expected)['path'], 'note.md')
            self.assertTrue(dedup._fs_title_scan(tmp, dedup.normalize_title(expected)))


if __name__ == '__main__':
    unittest.main()
