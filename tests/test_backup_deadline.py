"""Deadline covers a SQLite path-open hang and owns only this call's worker."""
import importlib.util
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution'
spec = importlib.util.spec_from_file_location('deadline_backup', EXEC / 'backup-snapshot.py')
backup = importlib.util.module_from_spec(spec); spec.loader.exec_module(backup)


def worker_has_stopped(pid):
    """/proc can disappear before open or return ESRCH during read."""
    try:
        state = (Path('/proc') / str(pid) / 'stat').read_text().split()[2]
    except (FileNotFoundError, ProcessLookupError):
        return True
    return state == 'Z'


class BackupDeadlineTests(unittest.TestCase):
    def test_proc_disappearance_races_are_stopped_but_other_errors_propagate(self):
        for exc in (FileNotFoundError(), ProcessLookupError()):
            with self.subTest(error=type(exc).__name__), mock.patch.object(Path, 'read_text', side_effect=exc):
                self.assertTrue(worker_has_stopped(123))
        for state, expected in [('Z', True), ('R', False), ('S', False)]:
            with self.subTest(state=state), mock.patch.object(Path, 'read_text', return_value=f'123 (python) {state} 1'):
                self.assertIs(worker_has_stopped(123), expected)
        with mock.patch.object(Path, 'read_text', side_effect=PermissionError()):
            with self.assertRaises(PermissionError): worker_has_stopped(123)

    def test_fifo_open_timeout_reaps_worker_preserves_archive_releases_lock(self):
        import fcntl
        for direct in (False, True):
            with self.subTest(direct=direct), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); vault = root / 'vault'; side = vault / '.secondbrain'; side.mkdir(parents=True)
                source = side / 'vault.fts5.db'
                with sqlite3.connect(source) as c: c.execute('CREATE TABLE access_log(value TEXT)')
                output = root / 'archive'; output.write_bytes(b'PRIOR')
                marker = root / 'worker-pid'; real = sqlite3.connect
                def substitute(database, *args, **kwargs):
                    if kwargs.get('uri'):
                        marker.write_text(str(os.getpid()))
                        source.unlink(); os.mkfifo(source)
                    return real(database, *args, **kwargs)
                before = time.monotonic()
                with mock.patch.object(backup, 'HISTORY_TIMEOUT_SECONDS', .2), mock.patch.object(backup.sqlite3, 'connect', side_effect=substitute):
                    with self.assertRaisesRegex(TimeoutError, 'wall deadline'):
                        if direct: backup.history_snapshot(source, output)
                        else: backup.archive(vault, output)
                self.assertLess(time.monotonic() - before, 3)
                self.assertEqual(output.read_bytes(), b'PRIOR')
                pid = int(marker.read_text())
                with self.assertRaises(ChildProcessError): os.waitpid(pid, os.WNOHANG)
                with self.assertRaises(ProcessLookupError): os.kill(pid, 0)
                self.assertFalse(list(root.glob('.sb-history-worker-*')))
                if not direct:
                    fd = os.open(side / 'write.lock', os.O_RDWR)
                    try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    finally: os.close(fd)
                source.unlink()
                # Real store write completes after the failed snapshot.
                proc = subprocess.run([sys.executable, str(EXEC / 'store.py'), '--vault', str(vault), 'capture', 'note', 'after-timeout', '--body', 'Recovered'], capture_output=True, text=True, timeout=5)
                self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_worker_crash_and_missing_source_do_not_publish(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); output = root / 'output'; output.write_bytes(b'PRIOR')
            with mock.patch.object(backup, '_history_snapshot', side_effect=lambda *a: os._exit(7)):
                with self.assertRaises(RuntimeError): backup.history_snapshot(root / 'unused', output)
            self.assertEqual(output.read_bytes(), b'PRIOR')
            self.assertFalse(backup.history_snapshot(root / 'absent', output))
            self.assertEqual(output.read_bytes(), b'PRIOR')
            self.assertFalse(list(root.glob('.sb-history-worker-*')))

    def test_parent_sigkill_worker_dies_and_does_not_hold_vault_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); vault = root / 'vault'; (vault / '.secondbrain').mkdir(parents=True)
            marker = root / 'worker'; output = root / 'output'; output.write_bytes(b'PRIOR')
            driver = """import importlib.util,sys,os,time
from pathlib import Path
spec=importlib.util.spec_from_file_location('b',sys.argv[1]);b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
def hang(*args):
 Path(sys.argv[4]).write_text(str(os.getpid()))
 while True: time.sleep(.05)
b._history_snapshot=hang
b.archive(sys.argv[2],sys.argv[3])
"""
            proc = subprocess.Popen([sys.executable, '-c', driver, str(EXEC / 'backup-snapshot.py'), str(vault), str(output), str(marker)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                deadline = time.monotonic() + 5
                while not marker.exists():
                    if time.monotonic() > deadline: self.fail('worker did not start')
                    time.sleep(.01)
                pid = int(marker.read_text()); proc.kill(); proc.communicate(timeout=5)
                deadline = time.monotonic() + 3
                while True:
                    if worker_has_stopped(pid): break
                    if time.monotonic() > deadline: self.fail('orphan worker still running')
                    time.sleep(.01)
                import fcntl
                fd = os.open(vault / '.secondbrain/write.lock', os.O_RDWR)
                try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                finally: os.close(fd)
                self.assertEqual(output.read_bytes(), b'PRIOR')
                # SIGKILL cannot promise cleanup; never sweep unknown paths.
            finally:
                if proc.poll() is None: proc.kill(); proc.communicate()

    def test_parent_sigterm_kills_reaps_worker_and_removes_owned_staging(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); vault = root / 'vault'; (vault / '.secondbrain').mkdir(parents=True)
            output = root / 'output'; output.write_bytes(b'PRIOR')
            unrelated = root / '.sb-history-worker-unrelated'; unrelated.mkdir(); (unrelated / 'keep').write_text('not ours')
            marker = root / 'worker'
            driver = '''import importlib.util,sys,os,time
from pathlib import Path
spec=importlib.util.spec_from_file_location('b',sys.argv[1]);b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
def hang(*args):
 Path(sys.argv[4]).write_text(str(os.getpid()))
 while True: time.sleep(.05)
b._history_snapshot=hang
b.archive(sys.argv[2],sys.argv[3])
'''
            proc = subprocess.Popen([sys.executable, '-c', driver, str(EXEC / 'backup-snapshot.py'), str(vault), str(output), str(marker)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                deadline = time.monotonic() + 5
                while not marker.exists():
                    if time.monotonic() > deadline: self.fail('worker did not start')
                    time.sleep(.01)
                pid = int(marker.read_text()); proc.terminate(); proc.communicate(timeout=5)
                self.assertNotEqual(proc.returncode, 0)
                with self.assertRaises(ProcessLookupError): os.kill(pid, 0)
                self.assertEqual(output.read_bytes(), b'PRIOR')
                self.assertEqual([p.name for p in root.glob('.sb-history-worker-*')], [unrelated.name])
                self.assertEqual((unrelated / 'keep').read_text(), 'not ours')
                import fcntl
                fd = os.open(vault / '.secondbrain/write.lock', os.O_RDWR)
                try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                finally: os.close(fd)
            finally:
                if proc.poll() is None: proc.kill(); proc.communicate()


if __name__ == '__main__': unittest.main()
