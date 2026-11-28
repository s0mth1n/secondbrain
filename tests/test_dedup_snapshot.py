"""Hard and advisory duplicate matches use one committed index generation."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution'
spec = importlib.util.spec_from_file_location('snapshot_dedup', EXEC / 'dedup.py')
dedup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dedup)


class DedupSnapshotTests(unittest.TestCase):
    def test_real_indexer_commit_between_reads_does_not_mix_classifications(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            note = root / 'brain/a.md'
            note.parent.mkdir()
            note.write_text('---\ntitle: quartz candidate\n---\nquartz evidence')

            def index():
                subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(root)],
                               check=True, capture_output=True)

            index()
            db = root / '.secondbrain/vault.fts5.db'
            real = sqlite3.connect
            with real(db) as writer:
                writer.execute('PRAGMA journal_mode=WAL')
            reader = real(db)
            closed = []

            class Cursor:
                def __init__(self, cursor):
                    self.cursor = cursor

                def fetchall(self):
                    rows = self.cursor.fetchall()
                    note.write_text('---\ntitle: quartz proposed\n---\nquartz evidence')
                    index()
                    return rows

            class Connection:
                def execute(self, sql, *args):
                    cursor = reader.execute(sql, *args)
                    return Cursor(cursor) if sql == 'SELECT path, title FROM nodes' else cursor

                def create_function(self, *args):
                    return reader.create_function(*args)

                def close(self):
                    closed.append(True)
                    reader.close()

            with mock.patch.object(dedup.sqlite3, 'connect', return_value=Connection()):
                result = dedup.find_duplicates('quartz proposed', db_path=str(db))
            self.assertEqual(result['hard'], [])
            self.assertEqual([r['title'] for r in result['similar']], ['quartz candidate'])
            self.assertEqual(closed, [True])
            current = dedup.find_duplicates('quartz proposed', db_path=str(db))
            self.assertEqual([r['title'] for r in current['hard']], ['quartz proposed'])
            self.assertEqual(current['similar'], [])

    def test_begin_failure_closes_and_propagates(self):
        error = sqlite3.OperationalError('begin refused')
        conn = mock.MagicMock()
        conn.execute.side_effect = error
        with mock.patch.object(dedup.os.path, 'isfile', return_value=True), mock.patch.object(
                dedup.sqlite3, 'connect', return_value=conn):
            with self.assertRaises(sqlite3.OperationalError) as caught:
                dedup.find_duplicates('quartz proposed', db_path='unused.db')
        self.assertIs(caught.exception, error)
        conn.execute.assert_called_once_with('BEGIN')
        conn.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
