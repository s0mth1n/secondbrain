#!/usr/bin/env python3
"""Private local working-tree archive plus allowlisted persistent SQLite history.

The cooperating store lock covers history snapshot and file scan, not Git or
external writers. Raw sidecar files, config and transcript archives stay out.
"""
import argparse
import fcntl
import os
from pathlib import Path
import sqlite3
import stat
import tarfile
import tempfile
import time

TABLES = ('revisions', 'access_log')
EXCLUDED = {'.venv', '.ruff_cache', '__pycache__', '.secondbrain', '.tmp'}


def history_snapshot(source, destination):
    """SQLite online backup first, then export only the known history tables.

    The derived index may contain raw intake; never include the full DB. Legacy
    access_log.query values, when present, are private history and retained.
    """
    try:
        mode = source.lstat().st_mode
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(mode):
        raise ValueError('history database exists but is not a regular file')
    deadline = time.monotonic() + 60
    def progress(*_):
        if time.monotonic() > deadline:
            raise TimeoutError('history snapshot exceeded60seconds')
    with sqlite3.connect(source.resolve().as_uri()+'?mode=ro', uri=True) as src:
        scratch = tempfile.TemporaryDirectory(prefix='sb-backup-sqlite-')
        snapshot = sqlite3.connect(str(Path(scratch.name)/'snapshot.db'))
        try:
            src.backup(snapshot, pages=128, progress=progress)
            with sqlite3.connect(destination) as out:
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
        finally:
            snapshot.close()
            scratch.cleanup()
    os.chmod(destination, 0o600)
    return True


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
        with tempfile.TemporaryDirectory(prefix='sb-backup-history-') as staging:
            history = Path(staging)/'vault.fts5.db'
            has_history = history_snapshot(sidecar/'vault.fts5.db', history)
            outfd, tmp = tempfile.mkstemp(prefix='.sb-backup-', dir=destination.parent)
            with os.fdopen(outfd,'wb') as output:
                with tarfile.open(fileobj=output,mode='w:gz') as tar:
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
    finally:
        if tmp is not None and os.path.exists(tmp):os.unlink(tmp)
        fcntl.flock(fd, fcntl.LOCK_UN);os.close(fd)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('vault');p.add_argument('destination')
    a=p.parse_args();archive(a.vault,a.destination)
