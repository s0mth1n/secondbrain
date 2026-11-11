"""A filesystem pathname must not become SQLite URI options or a fragment."""
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import store
import dedup


class SQLiteUriPathsTests(unittest.TestCase):
    def test_history_and_duplicate_guards_with_reserved_characters(self):
        for name in ['vault#fragment', 'vault?mode=ro', 'vault%23encoded',
                     'vault?immutable=1&mode=rw', 'vault space', 'vault-é']:
            with self.subTest(name=name):
                with tempfile.TemporaryDirectory() as root:
                    vault = Path(root) / name
                    vault.mkdir()
                    note = store.create_note(str(vault), 'note', 'first',
                                             title='URI identity', body='Synthetic',
                                             actor='uri-test', source='capture:synthetic')
                    history = store.revision_history(str(vault))
                    self.assertEqual(len(history), 1)
                    self.assertEqual(history[0]['revision'], note['revision'])
                    self.assertEqual(history[0]['actor'], 'uri-test')
                    self.assertEqual(history[0]['source'], 'capture:synthetic')
                    with self.assertRaises(store.DuplicateError):
                        store.create_note(str(vault), 'note', 'different-slug',
                                          title='URI identity', body='Duplicate')
                    subprocess.run([sys.executable, str(EXEC/'indexer.py'),
                                    '--rebuild', str(vault)], check=True,
                                   capture_output=True)
                    candidates = dedup.find_duplicates('URI identity',
                        db_path=store.db_path(str(vault)), vault=str(vault))
                    self.assertEqual(candidates['hard'][0]['path'], note['path'])
                    updated = store.update_note(str(vault), note['path'],
                        note['revision'], append='Later', actor='uri-update')
                    history = store.revision_history(str(vault), note['path'])
                    self.assertEqual(len(history), 2)
                    self.assertEqual(history[0]['revision'], updated['revision'])
                    self.assertEqual(history[0]['actor'], 'uri-update')
                    self.assertEqual(history[1]['source'], 'capture:synthetic')
                    with sqlite3.connect(store.db_path(str(vault))) as db:
                        self.assertEqual(db.execute('SELECT count(*) FROM revisions').fetchone()[0], 2)
                    # A read-only URI must not silently create a decoded sibling DB.
                    self.assertEqual({p.name for p in Path(root).iterdir()}, {name})

    def test_missing_history_is_read_only_and_does_not_create_database(self):
        with tempfile.TemporaryDirectory(prefix='uri-%23-#-') as root:
            self.assertEqual(store.revision_history(root), [])
            self.assertFalse((Path(root)/'.secondbrain').exists())



if __name__ == '__main__':
    unittest.main()
