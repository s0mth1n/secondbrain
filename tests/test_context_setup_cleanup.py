"""Startup fallback and setup exceptions release already-open SQLite readers."""
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution'
spec = importlib.util.spec_from_file_location('cleanup_context', EXEC / 'context.py')
context = importlib.util.module_from_spec(spec)
spec.loader.exec_module(context)


class ContextSetupCleanupTests(unittest.TestCase):
    def test_unreadable_schema_fallback_closes_real_connection(self):
        for malformed in (False, True):
            with self.subTest(malformed=malformed), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                db = root / 'index.db'
                if malformed:
                    db.write_bytes(b'not a database')
                else:
                    sqlite3.connect(db).close()
                note = root / 'brain/decisions/aster.md'
                note.parent.mkdir(parents=True)
                note.write_text('---\ntitle: Aster\nscope: aster\ntruth_state: active\n---\nEvidence')
                real = sqlite3.connect
                connections, closed = [], []

                class Tracked(sqlite3.Connection):
                    def close(self):
                        closed.append(True)
                        super().close()

                def connect(*args, **kwargs):
                    conn = real(*args, **kwargs, factory=Tracked)
                    connections.append(conn)
                    return conn

                try:
                    with mock.patch.multiple(context, DB_PATH=str(db), VAULT_DIR=root,
                                             BRAIN_DIR=str(root / 'brain')), mock.patch.object(
                                                 context.sqlite3, 'connect', side_effect=connect):
                        active, superseded = context.get_scoped_knowledge('aster')
                    self.assertEqual([r['title'] for r in active], ['Aster'])
                    self.assertEqual(superseded, [])
                    self.assertEqual(closed, [True])
                    with self.assertRaises(sqlite3.ProgrammingError):
                        connections[0].execute('SELECT 1')
                finally:
                    for conn in connections:
                        sqlite3.Connection.close(conn)

    def test_setup_interrupts_close_and_propagate_same_exception(self):
        for stage in ('schema', 'function', 'query'):
            with self.subTest(stage=stage):
                conn = mock.MagicMock()
                error = KeyboardInterrupt('interrupted setup')
                if stage == 'schema':
                    conn.execute.side_effect = error
                elif stage == 'function':
                    conn.create_function.side_effect = error
                else:
                    conn.execute.side_effect = [mock.MagicMock(), error]
                with mock.patch.object(context.os.path, 'isfile', return_value=True), mock.patch.object(
                        context.sqlite3, 'connect', return_value=conn):
                    with self.assertRaises(KeyboardInterrupt) as caught:
                        context.get_scoped_knowledge('aster')
                self.assertIs(caught.exception, error)
                conn.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
