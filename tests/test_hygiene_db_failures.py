"""Hygiene database setup failures precede canonical cleanup."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class HygieneDatabaseFailures(unittest.TestCase):
    def fixture(self, root):
        (root / 'brain').mkdir()
        (root / 'brain/old.md').write_text('oldtoken')
        projects = root / 'context/projects'; projects.mkdir(parents=True)
        for name in ('a.md', 'duplicate.md'): (projects / name).write_text('same')
        subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(root)], capture_output=True, check=True)
        (root / 'ghost.txt').touch()
        return root / '.secondbrain/vault.fts5.db'

    def run_shell(self, root, dry=False, env=None):
        return subprocess.run(['bash', str(EXEC / 'clean-vault.sh')] + (['--dry-run'] if dry else []), env={**os.environ, 'SECOND_BRAIN_DIR': str(root), **(env or {})}, capture_output=True, text=True, timeout=8)

    def refused(self, root, result, preflight=True):
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        self.assertIn('database operation failed', result.stderr)
        self.assertNotIn('Vault hygiene completed', result.stdout)
        if preflight:
            self.assertTrue((root / 'ghost.txt').exists())
            self.assertFalse((root / 'context/projects/duplicate.md').is_symlink())
            self.assertEqual((root / 'context/projects/duplicate.md').read_text(), 'same')

    def test_actual_write_lock_refuses_before_cleanup_then_retry_succeeds(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); db = self.fixture(root)
            with sqlite3.connect(db) as locked:
                locked.execute('BEGIN IMMEDIATE')
                self.refused(root, self.run_shell(root))
                # WAL read-only preview does not need the writer reservation.
                dry = self.run_shell(root, dry=True)
                self.assertEqual(dry.returncode, 0, dry.stderr)
                self.assertTrue((root / 'ghost.txt').exists())
            retry = self.run_shell(root)
            self.assertEqual(retry.returncode, 0, retry.stderr)
            self.assertFalse((root / 'ghost.txt').exists())
            self.assertTrue((root / 'context/projects/duplicate.md').is_symlink())

    def test_corrupt_and_missing_schema_refuse_before_apply_or_dryrun(self):
        for shape in ('corrupt', 'missing-table', 'missing-column'):
            for dry in (False, True):
                with self.subTest(shape=shape, dry=dry), tempfile.TemporaryDirectory() as temp:
                    root = Path(temp); db = self.fixture(root)
                    if shape == 'corrupt': db.write_bytes(b'not sqlite data')
                    else:
                        with sqlite3.connect(db) as conn:
                            conn.execute('DROP TABLE nodes')
                            if shape == 'missing-column': conn.execute('CREATE TABLE nodes(path TEXT)')
                    self.refused(root, self.run_shell(root, dry))

    def test_later_sql_failure_rolls_back_index_but_not_cleanup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); db = self.fixture(root)
            with sqlite3.connect(db) as conn: prior = conn.execute('SELECT path,content FROM vault ORDER BY path').fetchall()
            for name in ('a.md', 'b.md'): (root / 'brain' / name).write_text('newtoken')
            inject = root / '.inject'; inject.mkdir()
            (inject / 'sitecustomize.py').write_text('import indexer,sqlite3\nfrom pathlib import Path\nreal=indexer.upsert_note\ndef upsert(conn,path,*args):\n    if Path(path).name=="b.md": raise sqlite3.OperationalError("injected late SQL refusal")\n    return real(conn,path,*args)\nindexer.upsert_note=upsert\n')
            result = self.run_shell(root, env={'PYTHONPATH': str(inject) + os.pathsep + str(EXEC)})
            self.refused(root, result, preflight=False)
            self.assertFalse((root / 'ghost.txt').exists())
            self.assertTrue((root / 'context/projects/duplicate.md').is_symlink())
            with sqlite3.connect(db) as conn: self.assertEqual(conn.execute('SELECT path,content FROM vault ORDER BY path').fetchall(), prior)

    def test_readonly_lazy_write_refusal_reports_cleanup_started(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); db = self.fixture(root)
            with sqlite3.connect(db) as conn: prior = conn.execute('SELECT path,content FROM vault ORDER BY path').fetchall()
            (root / 'brain/new.md').write_text('newtoken')
            inject = root / '.inject'; inject.mkdir()
            (inject / 'sitecustomize.py').write_text('import sqlite3\nreal=sqlite3.connect\ndef connect(path,*args,**kw):\n    kw["uri"]=True\n    return real("file:"+str(path)+"?mode=ro",*args,**kw)\nsqlite3.connect=connect\n')
            result = self.run_shell(root, env={'PYTHONPATH': str(inject)})
            self.refused(root, result, preflight=False)
            self.assertIn('after cleanup started', result.stderr)
            self.assertNotIn('No cleanup changes attempted', result.stderr)
            self.assertFalse((root / 'ghost.txt').exists())
            self.assertTrue((root / 'context/projects/duplicate.md').is_symlink())
            with sqlite3.connect(db) as conn: self.assertEqual(conn.execute('SELECT path,content FROM vault ORDER BY path').fetchall(), prior)

    def test_active_zero_byte_wal_and_internal_state_not_purged(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); db = self.fixture(root)
            state = db.parent / 'empty-state'; state.touch()
            keeper = sqlite3.connect(db)
            try:
                keeper.execute('PRAGMA journal_mode=WAL')
                keeper.execute('PRAGMA wal_checkpoint(TRUNCATE)')
                wal = Path(str(db) + '-wal')
                self.assertTrue(wal.exists())
                self.assertEqual(wal.stat().st_size, 0)
                inode = wal.stat().st_ino
                result = self.run_shell(root)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(state.exists())
                self.assertTrue(wal.exists())
                self.assertEqual(wal.stat().st_ino, inode)
                self.assertEqual(keeper.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
                keeper.execute('CREATE TABLE live_connection_test(value TEXT)')
                keeper.execute('INSERT INTO live_connection_test VALUES (?)', ('survived',))
                keeper.commit()
                with sqlite3.connect(db) as reader:
                    self.assertEqual(reader.execute('SELECT value FROM live_connection_test').fetchone()[0], 'survived')
            finally:
                keeper.close()

    def test_committed_heal_survives_idle_wal_holder_kill(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); db = self.fixture(root)
            (root / 'brain/old.md').unlink()
            (root / 'brain/new.md').write_text('newtoken')
            driver = 'import sqlite3,sys,time; c=sqlite3.connect(sys.argv[1]); c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA wal_checkpoint(TRUNCATE)"); print("ready",flush=True); time.sleep(30)'
            holder = subprocess.Popen([sys.executable, '-c', driver, str(db)], stdout=subprocess.PIPE, text=True)
            try:
                self.assertEqual(holder.stdout.readline().strip(), 'ready')
                wal = Path(str(db) + '-wal')
                self.assertEqual(wal.stat().st_size, 0)
                inode = wal.stat().st_ino
                result = self.run_shell(root)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(wal.stat().st_ino, inode)
                # Kill rather than normal close: no helpful checkpoint by holder.
                holder.kill(); holder.wait()
                with sqlite3.connect(db) as reader:
                    paths = {row[0] for row in reader.execute('SELECT path FROM vault')}
                    self.assertIn('brain/new.md', paths)
                    self.assertNotIn('brain/old.md', paths)
                    self.assertEqual(reader.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            finally:
                if holder.poll() is None: holder.kill(); holder.wait()
                holder.stdout.close()

    def test_legacy_substring_purge_exclusions_remain(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.fixture(root)
            protected = []
            for name in ('.github', '.gitlab', 'x.venv', 'my.git.dir'):
                folder = root / name; folder.mkdir()
                note = folder / 'empty.txt'; note.touch(); protected.append(note)
            result = self.run_shell(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            for note in protected:
                self.assertTrue(note.exists(), note)
            self.assertFalse((root / 'ghost.txt').exists())


if __name__ == '__main__':
    unittest.main()
