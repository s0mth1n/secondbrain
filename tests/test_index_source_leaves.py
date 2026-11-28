"""Indexer refuses unreadable/special leaves instead of hanging or succeeding."""
import importlib.util
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution/indexer.py'
spec = importlib.util.spec_from_file_location('index_leaf_tests', EXEC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class IndexLeaves(unittest.TestCase):
    def test_actual_cli_special_leaves_preserve_prior_index(self):
        for shape in ('fifo', 'socket', 'symlink-fifo'):
            for operation in ('--rebuild', '--upsert'):
                with self.subTest(shape=shape, operation=operation), tempfile.TemporaryDirectory() as temp:
                    root = Path(temp); notes = root / 'brain'; notes.mkdir()
                    good = notes / 'good.md'; good.write_bytes(b'---\ntitle: Original\n---\noriginaltoken\r\n')
                    db = root / '.secondbrain/vault.fts5.db'
                    subprocess.run([sys.executable, str(EXEC), '--rebuild', str(root)], capture_output=True, check=True, timeout=3)
                    with sqlite3.connect(db) as conn:
                        prior = conn.execute('SELECT path,content FROM vault').fetchall()
                    bad = notes / 'bad.md'; sock = None
                    if shape == 'fifo': os.mkfifo(bad)
                    elif shape == 'socket':
                        sock = socket.socket(socket.AF_UNIX); sock.bind(str(bad))
                    else:
                        fifo = root / 'non-md-pipe'; os.mkfifo(fifo); bad.symlink_to(fifo)
                    try:
                        args = [operation] + ([str(bad)] if operation == '--upsert' else [])
                        result = subprocess.run([sys.executable, str(EXEC), *args, str(root)], capture_output=True, text=True, timeout=3)
                        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
                        self.assertIn('bad.md', result.stderr)
                        self.assertNotIn('Traceback', result.stderr)
                        self.assertNotIn('[OK]', result.stdout)
                        with sqlite3.connect(db) as conn:
                            self.assertEqual(conn.execute('SELECT path,content FROM vault').fetchall(), prior)
                    finally:
                        if sock: sock.close()

    def test_mid_rebuild_and_upsert_read_failure_roll_back(self):
        for operation in ('rebuild', 'upsert'):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); (root / 'brain').mkdir()
                note = root / 'brain/good.md'; note.write_text('originaltoken')
                db = root / '.secondbrain/vault.fts5.db'
                mod.rebuild_index(str(root), str(db))
                with sqlite3.connect(db) as conn:
                    prior = conn.execute('SELECT path,content FROM vault').fetchall()
                real = mod.read_index_text
                def fail_body(path, limit):
                    if limit == 500_000: raise mod.IndexReadError('injected source denial')
                    return real(path, limit)
                with mock.patch.object(mod, 'read_index_text', fail_body), self.assertRaises(mod.IndexReadError):
                    if operation == 'rebuild': mod.rebuild_index(str(root), str(db))
                    else:
                        with sqlite3.connect(db) as conn:
                            with conn: mod.upsert_note(conn, str(note), str(root), {})
                with sqlite3.connect(db) as conn:
                    self.assertEqual(conn.execute('SELECT path,content FROM vault').fetchall(), prior)

    def test_existing_regular_text_semantics_and_inside_symlink_retained(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); (root / 'brain').mkdir()
            note = root / 'brain/original.md'; note.write_bytes(b'---\r\ntitle: Original\r\n---\r\nbody\xff\r\n')
            linked = root / 'brain/link.md'; linked.symlink_to(note)
            db = root / '.secondbrain/vault.fts5.db'
            mod.rebuild_index(str(root), str(db))
            with sqlite3.connect(db) as conn:
                rows = conn.execute('SELECT path,content FROM vault ORDER BY path').fetchall()
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0][1], note.read_text(errors='replace'))
            self.assertEqual(rows[0][1], rows[1][1])


if __name__ == '__main__':
    unittest.main()
