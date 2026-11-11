"""Scoped FTS rebuild rollback and metadata preservation, synthetic vaults only."""
import contextlib
import importlib.util
import io
import json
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
REAL_CONNECT = sqlite3.connect


def load_indexer():
    spec = importlib.util.spec_from_file_location('sb_atomic_indexer', EXEC / 'indexer.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RebuildAtomicityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name)
        self.db = self.vault / '.secondbrain/vault.fts5.db'
        self.ix = load_indexer()
        (self.vault / 'brain/notes').mkdir(parents=True)
        (self.vault / 'INDEX.md').write_text('# Synthetic index\n')
        self.note = self.vault / 'brain/notes/first.md'
        self.note.write_text('---\ntitle: First\nwiki_key: first\n---\nOriginal anchor evidence [[missing-target]].\n')
        (self.vault / 'brain/notes/second.md').write_text('# Second\nCompanion evidence.\n')
        self.rebuild()
        with REAL_CONNECT(self.db) as conn:
            conn.executescript('''
                CREATE TABLE revisions(id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT, revision TEXT,
                                       actor TEXT, source TEXT, ts REAL);
                INSERT INTO revisions(path,revision,actor,source,ts) VALUES('first','v1','synthetic','fixture',1);
                CREATE TABLE access_log(id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT, query TEXT, ts REAL);
                INSERT INTO access_log(path,query,ts) VALUES('first',NULL,2);
                CREATE TABLE unrelated_private_metadata(id INTEGER PRIMARY KEY, value TEXT);
                INSERT INTO unrelated_private_metadata VALUES(7,'preserve this fixture');
                CREATE INDEX custom_metadata_index ON unrelated_private_metadata(value);
            ''')
        self.before = self.snapshot()

    def tearDown(self):
        self.tmp.cleanup()

    def rebuild(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.ix.rebuild_index(str(self.vault), str(self.db))

    def snapshot(self):
        with REAL_CONNECT(self.db) as conn:
            return {name: conn.execute('SELECT * FROM '+name+' ORDER BY 1').fetchall()
                    for name in ('vault', 'nodes', 'edges', 'revisions', 'access_log',
                                 'unrelated_private_metadata', 'sqlite_sequence')}

    def test_success_updates_derived_data_preserves_all_other_tables_and_source_bytes(self):
        self.note.write_text('# First\nUpdated anchor evidence.\n')
        source = {str(p):p.read_bytes() for p in self.vault.rglob('*.md')}
        self.rebuild()
        after = self.snapshot()
        self.assertNotEqual(self.before['vault'], after['vault'])
        for table in ('revisions', 'access_log', 'unrelated_private_metadata', 'sqlite_sequence'):
            self.assertEqual(self.before[table], after[table], table)
        self.assertEqual(source, {str(p):p.read_bytes() for p in self.vault.rglob('*.md')})
        with REAL_CONNECT(self.db) as conn:
            self.assertIsNotNone(conn.execute("SELECT name FROM sqlite_master WHERE name='custom_metadata_index'").fetchone())

    def test_mid_upsert_failure_rolls_back_old_index_and_closes_connection(self):
        self.note.write_text('# First\nA change that must not partially commit.\n')
        calls = []
        real = self.ix.upsert_note
        def fail_second(*a, **kw):
            calls.append(1)
            if len(calls) == 2:
                raise RuntimeError('injected upsert failure')
            return real(*a, **kw)
        connections = []
        class Tracked(sqlite3.Connection):
            closed = False
            def close(self):
                self.closed = True
                return super().close()
        def connect(*a, **kw):
            conn = REAL_CONNECT(*a, factory=Tracked, **kw)
            connections.append(conn)
            return conn
        with mock.patch.object(self.ix.sqlite3, 'connect', side_effect=connect), \
             mock.patch.object(self.ix, 'upsert_note', side_effect=fail_second):
            with self.assertRaisesRegex(RuntimeError, 'injected'):
                self.rebuild()
        self.assertTrue(connections and all(c.closed for c in connections))
        self.assertEqual(self.before, self.snapshot())
        self.rebuild()  # a later successful rebuild remains possible
        self.assertNotEqual(self.before['vault'], self.snapshot()['vault'])

    def test_ddl_failure_after_each_destructive_stage_preserves_old_index(self):
        for fail_sql in ('DROP TABLE IF EXISTS edges', 'DROP TABLE IF EXISTS nodes',
                         'CREATE VIRTUAL TABLE', 'CREATE TABLE IF NOT EXISTS nodes'):
            with self.subTest(stage=fail_sql):
                class BrokenDDL(sqlite3.Connection):
                    def execute(self, sql, *a, **kw):
                        if sql.strip().startswith(fail_sql):
                            raise sqlite3.OperationalError('injected schema failure')
                        return super().execute(sql, *a, **kw)
                def connect(*a, **kw):
                    return REAL_CONNECT(*a, factory=BrokenDDL, **kw)
                with mock.patch.object(self.ix.sqlite3, 'connect', side_effect=connect):
                    with self.assertRaises(sqlite3.OperationalError):
                        self.rebuild()
                self.assertEqual(self.before, self.snapshot())

    def test_reader_sees_old_index_until_commit_then_new_index(self):
        self.note.write_text('# First\nNew reader snapshot evidence.\n')
        seen = []
        real = self.ix.upsert_note
        def observe(*a, **kw):
            seen.append(self.snapshot())  # separate WAL reader during write transaction
            return real(*a, **kw)
        with mock.patch.object(self.ix, 'upsert_note', side_effect=observe):
            self.rebuild()
        self.assertTrue(seen)
        self.assertTrue(all(row == self.before for row in seen))
        self.assertNotEqual(self.before['vault'], self.snapshot()['vault'])

    def test_busy_writer_fails_without_replacing_any_tables(self):
        blocker = REAL_CONNECT(self.db)
        blocker.execute('BEGIN IMMEDIATE')
        def quick_connect(*a, **kw):
            kw['timeout'] = 0.05
            return REAL_CONNECT(*a, **kw)
        try:
            with mock.patch.object(self.ix.sqlite3, 'connect', side_effect=quick_connect):
                with self.assertRaises(sqlite3.OperationalError):
                    self.rebuild()
        finally:
            blocker.rollback()
            blocker.close()
        self.assertEqual(self.before, self.snapshot())

    def test_metadata_writer_waits_then_preserves_its_write(self):
        import threading
        started, written = threading.Event(), threading.Event()
        errors = []
        def writer():
            try:
                with REAL_CONNECT(self.db, timeout=3) as conn:
                    started.set()
                    conn.execute("INSERT INTO unrelated_private_metadata VALUES(8,'concurrent writer')")
                written.set()
            except BaseException as exc:
                errors.append(exc)
        thread = threading.Thread(target=writer)
        real = self.ix.upsert_note
        first = True
        def during(*a, **kw):
            nonlocal first
            if first:
                first = False
                thread.start()
                self.assertTrue(started.wait(2))
                self.assertFalse(written.wait(0.05))  # rebuild owns the SQLite writer slot
            return real(*a, **kw)
        try:
            with mock.patch.object(self.ix, 'upsert_note', side_effect=during):
                self.rebuild()
        finally:
            if thread.ident is not None:
                thread.join(4)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertTrue(written.is_set())
        after = self.snapshot()
        self.assertIn((8, 'concurrent writer'), after['unrelated_private_metadata'])
        self.assertEqual(self.before['revisions'], after['revisions'])
        self.assertEqual(self.before['access_log'], after['access_log'])

    def test_two_process_rebuilds_finish_with_complete_index_and_metadata(self):
        cmd = [sys.executable, str(EXEC/'indexer.py'), '--rebuild', str(self.vault)]
        procs = [subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
        for proc in procs:
            out, error = proc.communicate(timeout=10)
            self.assertEqual(proc.returncode, 0, error.decode())
            self.assertIn(b'[OK] Rebuilt', out)
        self.assertEqual(self.before, self.snapshot())

    def test_first_build_failure_leaves_no_partial_derived_schema_and_can_retry(self):
        fresh = self.vault/'fresh-db'/'index.db'
        with mock.patch.object(self.ix, 'upsert_note', side_effect=RuntimeError('first build failure')):
            with self.assertRaises(RuntimeError):
                self.ix.rebuild_index(str(self.vault), str(fresh))
        with REAL_CONNECT(fresh) as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertFalse({'vault', 'nodes', 'edges'} & tables)
        self.ix.rebuild_index(str(self.vault), str(fresh))
        with REAL_CONNECT(fresh) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM nodes').fetchone()[0], 3)

    def test_keyboard_interrupt_rolls_back(self):
        with mock.patch.object(self.ix, 'upsert_note', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.rebuild()
        self.assertEqual(self.before, self.snapshot())

    def test_process_exit_during_rebuild_preserves_committed_index(self):
        marker = self.vault / 'ready'
        script = '''import sys,time
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import indexer
real=indexer.upsert_note
def pause(*a,**kw):
    Path(sys.argv[4]).write_text('ready')
    time.sleep(60)
    return real(*a,**kw)
indexer.upsert_note=pause
indexer.rebuild_index(sys.argv[2],sys.argv[3])
'''
        proc = subprocess.Popen([sys.executable, '-c', script, str(EXEC), str(self.vault),
                                 str(self.db), str(marker)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            deadline = time.monotonic()+8
            while not marker.exists() and proc.poll() is None and time.monotonic()<deadline:
                time.sleep(0.02)
            self.assertTrue(marker.exists(), 'child never reached in-transaction upsert')
            proc.kill()  # OS closes connection; no Python finally can run
            proc.communicate(timeout=5)
            self.assertEqual(self.before, self.snapshot())
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.communicate(timeout=5)


if __name__ == '__main__':
    unittest.main()
