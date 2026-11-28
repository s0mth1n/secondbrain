"""At most two full archive attempts on explicit scan mutation only."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import sqlite3
import tarfile
import tempfile
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution'
spec = importlib.util.spec_from_file_location('retry_backup', EXEC / 'backup-snapshot.py')
backup = importlib.util.module_from_spec(spec); spec.loader.exec_module(backup)


class BackupRetryTests(unittest.TestCase):
    def test_editor_temp_churn_transient_recovers_sustained_refuses(self):
        for pattern in ('root_temp', 'excluded_root', 'atomic_save'):
            for sustained in (False, True):
                with self.subTest(pattern=pattern, sustained=sustained), tempfile.TemporaryDirectory() as temp:
                    root = Path(temp); vault = root / 'vault'; vault.mkdir()
                    note = vault / 'note.md'; note.write_text('original')
                    output = root / 'out'; output.write_bytes(b'PRIOR')
                    calls = []; history_calls = []; real_add = backup.CheckedTarFile.addfile; real_history = backup.history_snapshot
                    def history(*args):
                        history_calls.append(args[1])
                        return real_history(*args)
                    def addfile(self, info, fileobj=None):
                        result = real_add(self, info, fileobj)
                        if info.name == './note.md':
                            calls.append(1)
                            if sustained or len(calls) == 1:
                                if pattern == 'root_temp':
                                    p = vault / '.editor.swp'; p.write_text('temp'); p.unlink()
                                elif pattern == 'excluded_root':
                                    p = vault / '.ruff_cache'; p.mkdir(); p.rmdir()
                                else:
                                    p = vault / '.note.save'; p.write_text('saved'); p.replace(note)
                        return result
                    messages = io.StringIO()
                    with mock.patch.object(backup.CheckedTarFile, 'addfile', addfile), mock.patch.object(backup, 'history_snapshot', history), contextlib.redirect_stderr(messages):
                        if sustained:
                            with self.assertRaises(backup.SourceChanged): backup.archive(vault, output)
                        else: backup.archive(vault, output)
                    self.assertEqual(len(calls), 2)
                    self.assertEqual(len(history_calls), 2)
                    self.assertNotEqual(history_calls[0], history_calls[1])
                    self.assertTrue(all(not p.parent.exists() for p in history_calls))
                    self.assertFalse(list(root.glob('.sb-backup-*')))
                    self.assertIn('retrying once', messages.getvalue())
                    if sustained:
                        self.assertEqual(output.read_bytes(), b'PRIOR')
                        self.assertIn('both attempts refused', messages.getvalue())
                    else:
                        self.assertIn('attempt 2/2', messages.getvalue())
                        with tarfile.open(output) as tar:
                            self.assertEqual(tar.extractfile('./note.md').read(), b'saved' if pattern == 'atomic_save' else b'original')
                            self.assertFalse(any('editor' in i.name or 'ruff_cache' in i.name for i in tar.getmembers()))

    def test_retry_refreshes_actual_history_and_keeps_cooperative_lock(self):
        import fcntl
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); vault = root / 'vault'; side = vault / '.secondbrain'; side.mkdir(parents=True)
            source = side / 'vault.fts5.db'
            with sqlite3.connect(source) as c: c.execute('CREATE TABLE access_log(value TEXT)'); c.execute("INSERT INTO access_log VALUES ('first')")
            (vault / 'note').write_text('original'); output = root / 'out'; real = backup.CheckedTarFile.addfile; calls = []
            # Capture the test case separately from TarFile's self.
            case = self
            def bound(tar, info, fileobj=None):
                result = real(tar, info, fileobj)
                if info.name == './note':
                    calls.append(1)
                    fd = os.open(side / 'write.lock', os.O_RDWR)
                    try:
                        with case.assertRaises(BlockingIOError): fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    finally: os.close(fd)
                    if len(calls) == 1:
                        with sqlite3.connect(source) as c: c.execute("INSERT INTO access_log VALUES ('second')")
                        p = vault / '.editor.swp'; p.touch(); p.unlink()
                return result
            with mock.patch.object(backup.CheckedTarFile, 'addfile', bound): backup.archive(vault, output)
            with tarfile.open(output) as tar: data = tar.extractfile('./.secondbrain/vault.fts5.db').read()
            restored = root / 'restored.db'; restored.write_bytes(data)
            with sqlite3.connect(restored) as c: self.assertEqual(c.execute('SELECT value FROM access_log').fetchall(), [('first',), ('second',)])
            self.assertEqual(len(calls), 2)

    def test_non_sourcechanged_errors_never_retry(self):
        errors = [sqlite3.DatabaseError('corrupt'), PermissionError('permission'), OSError('disk'), TimeoutError('deadline'), RuntimeError('unknown')]
        for phase in ('history', 'scan'):
            for error in errors:
                with self.subTest(phase=phase, error=type(error).__name__), tempfile.TemporaryDirectory() as temp:
                    root = Path(temp); vault = root / 'vault'; vault.mkdir(); (vault / 'note').write_text('original')
                    output = root / 'out'; output.write_bytes(b'PRIOR')
                    history = mock.patch.object(backup, 'history_snapshot', side_effect=error) if phase == 'history' else mock.patch.object(backup.CheckedTarFile, 'addfile', side_effect=error)
                    with history as call:
                        with self.assertRaises(type(error)): backup.archive(vault, output)
                    self.assertEqual(call.call_count, 1)
                    self.assertEqual(output.read_bytes(), b'PRIOR')
                    self.assertFalse(list(root.glob('.sb-backup-*')))

    def test_existing_excluded_child_write_does_not_need_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); vault = root / 'vault'; vault.mkdir(); (vault / '.tmp').mkdir(); (vault / 'note').write_text('original')
            output = root / 'out'; real = backup.CheckedTarFile.addfile; calls = []
            def addfile(self, info, fileobj=None):
                result = real(self, info, fileobj)
                if info.name == './note': calls.append(1); (vault / '.tmp/editor').write_text('temp')
                return result
            messages = io.StringIO()
            with mock.patch.object(backup.CheckedTarFile, 'addfile', addfile), contextlib.redirect_stderr(messages): backup.archive(vault, output)
            self.assertEqual(len(calls), 1)
            self.assertIn('attempt 1/2', messages.getvalue())
            self.assertNotIn('retry', messages.getvalue())


if __name__ == '__main__': unittest.main()
