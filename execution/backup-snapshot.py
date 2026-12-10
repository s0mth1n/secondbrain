#!/usr/bin/env python3
"""Private local working-tree archive plus allowlisted persistent SQLite history.

The cooperating store lock covers history snapshot and file scan, not Git or
external writers. Source identity checks detect observed DB path replacement,
not arbitrary ABA swaps. An isolated worker bounds SQLite path open time. Raw sidecar files, config and transcript archives stay out.
"""
import argparse
import ctypes
import json
import signal
import sys
import fcntl
import os
from pathlib import Path
import sqlite3
import stat
import tarfile
import tempfile
import time
import threading

TABLES = ('revisions', 'access_log')
EXCLUDED = {'.venv', '.ruff_cache', '__pycache__', '.secondbrain', '.tmp'}


def _history_snapshot(source, destination):
    """SQLite online backup first, then export only the known history tables.

    The derived index may contain raw intake; never include the full DB. Legacy
    access_log.query values, when present, are private history and retained.
    """
    source = Path(source)
    try:
        original = source.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(original.st_mode):
        raise ValueError('history database exists but is not a regular file')
    identity = (original.st_dev, original.st_ino)
    def verify_source():
        try:
            current = source.lstat()
        except OSError as exc:
            raise ValueError('history database path changed during snapshot') from exc
        if not stat.S_ISREG(current.st_mode) or (current.st_dev, current.st_ino) != identity:
            raise ValueError('history database path changed during snapshot')
    # Cooperative lock excludes supported writers. These checks additionally
    # detect observed replacements by noncooperating writers, not arbitrary ABA
    # swaps between checks. Do not use immutable/proc-FD SQLite opens: committed
    # WAL rows must remain part of the online backup.
    verify_source()
    deadline = time.monotonic() + 60
    def progress(*_):
        if time.monotonic() > deadline:
            raise TimeoutError('history snapshot exceeded60seconds')
    with sqlite3.connect(source.absolute().as_uri()+'?mode=ro', uri=True) as src:
        verify_source()
        scratch = tempfile.TemporaryDirectory(prefix='.sb-backup-sqlite-', dir=Path(destination).absolute().parent)
        snapshot = sqlite3.connect(str(Path(scratch.name)/'snapshot.db'))
        try:
            src.backup(snapshot, pages=128, progress=progress)
            verify_source()
            exported = Path(scratch.name)/'history.db'
            with sqlite3.connect(exported) as out:
                for name in TABLES:
                    schema = snapshot.execute(
                        "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
                    if schema is None:
                        continue
                    out.execute(schema[0])
                    rows = snapshot.execute('SELECT * FROM "'+name+'"')
                    columns = len(rows.description)
                    out.executemany('INSERT INTO "'+name+'" VALUES ('+','.join('?'*columns)+')', rows)
                    # AUTOINCREMENT high-water marks matter after deleted rows.
                    has_seq = snapshot.execute("SELECT 1 FROM sqlite_master WHERE name='sqlite_sequence'").fetchone()
                    if has_seq:
                        seq = snapshot.execute('SELECT seq FROM sqlite_sequence WHERE name=?', (name,)).fetchone()
                        if seq:
                            out.execute('DELETE FROM sqlite_sequence WHERE name=?',(name,))
                            out.execute('INSERT INTO sqlite_sequence(name,seq) VALUES (?,?)',(name,seq[0]))
                    for (sql,) in snapshot.execute(
                        "SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name=? AND sql IS NOT NULL", (name,)):
                        out.execute(sql)
                if out.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise RuntimeError('history integrity check failed')
            verify_source()
            os.chmod(exported, 0o600)
            os.replace(exported, destination)
        finally:
            snapshot.close()
            scratch.cleanup()
    return True


HISTORY_TIMEOUT_SECONDS = 60

def history_snapshot(source, destination, lock_fd=None):
    """Bound SQLite open/backup/export in an owned child and private staging.

    The parent alone publishes output, owns staging cleanup and the archive
    lock. SIGKILL of the parent cannot run cleanup; no startup sweep is used.
    """
    destination = Path(destination).absolute()
    with tempfile.TemporaryDirectory(prefix='.sb-history-worker-', dir=destination.parent) as work:
        result = Path(work)/'history.db'
        parent_pid = os.getpid()
        read_fd, write_fd = os.pipe()
        try:
            pid = os.fork()
        except BaseException:
            os.close(read_fd); os.close(write_fd)
            raise
        if pid == 0:
            # Linux parent-death guard also covers an uncatchable parent kill.
            # Check getppid after installation to close the fork/prctl race.
            libc = ctypes.CDLL(None, use_errno=True)
            if libc.prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent_pid:
                os._exit(1)
            os.close(read_fd)
            if lock_fd is not None:
                os.close(lock_fd)
            try:
                found = _history_snapshot(source, result)
                status = 0 if found else 10
            except BaseException as exc:
                # Bounded message cannot fill the pipe while parent waits.
                payload = json.dumps({'type': type(exc).__name__, 'message': str(exc)[:512]}).encode()[:3072]
                try: os.write(write_fd, payload)
                except OSError: pass
                status = 1
            os.close(write_fd)
            os._exit(status)
        os.close(write_fd)
        reaped = False
        handlers = {}
        def interrupted(signum, frame):
            raise InterruptedError('history worker interrupted by signal ' + str(signum))
        try:
            if threading.current_thread() is threading.main_thread():
                for sig in (signal.SIGTERM, signal.SIGHUP):
                    handlers[sig] = signal.signal(sig, interrupted)
            deadline = time.monotonic() + HISTORY_TIMEOUT_SECONDS
            while True:
                done, status = os.waitpid(pid, os.WNOHANG)
                if done:
                    reaped = True
                    break
                if time.monotonic() >= deadline:
                    raise TimeoutError('history worker exceeded wall deadline')
                time.sleep(.01)
            payload = os.read(read_fd, 4096)
            if not os.WIFEXITED(status):
                raise RuntimeError('history worker terminated without a result')
            code = os.WEXITSTATUS(status)
            if code == 10:
                return False
            if code != 0:
                try: error = json.loads(payload)
                except (ValueError, UnicodeError): error = {}
                cls = {'ValueError': ValueError, 'TimeoutError': TimeoutError,
                       'OperationalError': sqlite3.OperationalError,
                       'DatabaseError': sqlite3.DatabaseError}.get(error.get('type'), RuntimeError)
                raise cls(error.get('message', 'history worker failed'))
            os.chmod(result, 0o600)
            os.replace(result, destination)
            return True
        finally:
            if not reaped:
                # Kill only our unreaped PID, never a name-matched process.
                try: os.kill(pid, signal.SIGKILL)
                except ProcessLookupError: pass
                os.waitpid(pid, 0)
            os.close(read_fd)
            for sig, handler in handlers.items():
                signal.signal(sig, handler)


def _file_revision(value):
    return (value.st_dev, value.st_ino, value.st_mode, value.st_size,
            value.st_mtime_ns, value.st_ctime_ns)

SCAN_ATTEMPTS = 2

class SourceChanged(ValueError):
    """An observed file-scan race, eligible for one fresh attempt."""

class CheckedTarFile(tarfile.TarFile):
    """Refuse observed stat/open/read changes, preserving tar's link format."""
    def add(self, name, arcname=None, recursive=True, *, filter=None):
        before = os.lstat(name)
        info = self.gettarinfo(name, arcname)
        if info is None:
            return
        if filter is not None:
            info = filter(info)
            if info is None:
                return
        expected = _file_revision(before)
        def verify():
            if _file_revision(os.lstat(name)) != expected:
                raise SourceChanged('archive source changed during scan: ' + str(name))
        verify()
        if info.isreg():
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'rb') as source:
                if not stat.S_ISREG(os.fstat(source.fileno()).st_mode) or _file_revision(os.fstat(source.fileno())) != expected:
                    raise SourceChanged('archive source changed before read: ' + str(name))
                self.addfile(info, source)
                if _file_revision(os.fstat(source.fileno())) != expected:
                    raise SourceChanged('archive source changed during read: ' + str(name))
                verify()
        elif info.isdir():
            self.addfile(info)
            if recursive:
                for item in sorted(os.listdir(name)):
                    verify()
                    self.add(os.path.join(name, item), os.path.join(info.name, item), recursive, filter=filter)
            verify()
        else:
            # Symlink/hardlink/device/FIFO entries contain no read payload.
            self.addfile(info)
            verify()


def archive(vault, destination):
    vault = Path(vault).resolve()
    target = Path(destination).absolute()
    destination = target.parent.resolve()/target.name
    if destination.is_relative_to(vault):
        raise ValueError('backup destination must be outside vault')
    sidecar = vault/'.secondbrain'
    if sidecar.is_symlink():
        raise ValueError('refusing symlinked sidecar directory')
    sidecar.mkdir(exist_ok=True)
    lock = sidecar/'write.lock'
    fd = os.open(lock, os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW, 0o600)
    tmp = None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        for attempt in range(1, SCAN_ATTEMPTS + 1):
            try:
                with tempfile.TemporaryDirectory(prefix='sb-backup-history-') as staging:
                    history = Path(staging)/'vault.fts5.db'
                    has_history = history_snapshot(sidecar/'vault.fts5.db', history, fd)
                    outfd, tmp = tempfile.mkstemp(prefix='.sb-backup-', dir=destination.parent)
                    with os.fdopen(outfd,'wb') as output:
                        with CheckedTarFile.open(fileobj=output,mode='w:gz') as tar:
                            def filtered(info):
                                if any(p in EXCLUDED for p in Path(info.name).parts):
                                    return None
                                return info
                            tar.add(vault, arcname='.', filter=filtered)
                            if has_history:
                                # Explicit addition bypasses broad sidecar exclusion.
                                tar.add(history, arcname='./.secondbrain/vault.fts5.db')
                        output.flush();os.fsync(output.fileno())
                    os.replace(tmp,destination);tmp=None
                print(f'[OK] Archive scan completed on attempt {attempt}/{SCAN_ATTEMPTS}.', file=sys.stderr)
                return
            except SourceChanged:
                if tmp is not None and os.path.exists(tmp):
                    os.unlink(tmp)
                    tmp = None
                if attempt == SCAN_ATTEMPTS:
                    print('[FAIL] Archive source kept changing; both attempts refused. Prior archive retained.', file=sys.stderr)
                    raise
                print('[WARN] Archive source changed; discarding attempt 1/2 and retrying once with fresh history and files.', file=sys.stderr)

    finally:
        if tmp is not None and os.path.exists(tmp):os.unlink(tmp)
        fcntl.flock(fd, fcntl.LOCK_UN);os.close(fd)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('vault');p.add_argument('destination')
    a=p.parse_args();archive(a.vault,a.destination)
