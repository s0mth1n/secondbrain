"""Sync v2 snapshots then refreshes retrieval under cooperative store exclusion."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class SyncV2(unittest.TestCase):
    def git(self, root, *args):
        return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()

    def fixture(self, root, ci=0):
        (root / 'execution').mkdir()
        (root / '.gitignore').write_text('.secondbrain/\n.gate/\n')
        (root / 'brain').mkdir()
        (root / 'brain/note.md').write_text('---\ntitle: Initial\n---\ninitialtoken\n')
        (root / '.gate').mkdir()
        validation = root / 'execution/ci-validate.sh'
        validation.write_text('#!/bin/sh\nexit '+str(ci)+'\n'); validation.chmod(0o755)
        # Broken maintenance would prevent snapshots in28, must never run here.
        maintenance = root / 'execution/clean-vault.sh'
        maintenance.write_text('#!/bin/sh\ntouch maintenance-called\nexit 9\n'); maintenance.chmod(0o755)
        self.git(root, 'init', '-q'); self.git(root, 'config', 'user.name', 'Fixture')
        self.git(root, 'config', 'user.email', 'fixture@example.invalid')
        self.git(root, 'add', '-A'); self.git(root, 'commit', '-qm', 'initial')

    def launch(self, root, script='auto-sync.sh', extra=None):
        return subprocess.Popen(['bash', str(EXEC / script)], env={**os.environ, 'SECOND_BRAIN_DIR': str(root), **(extra or {})}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def finish(self, proc):
        try:
            out, err = proc.communicate(timeout=8)
            return proc.returncode, out, err
        finally:
            if proc.poll() is None: proc.kill(); proc.communicate()

    def wait_for(self, path):
        deadline = time.monotonic() + 5
        while not path.exists() and time.monotonic() < deadline: time.sleep(.01)
        self.assertTrue(path.exists(), str(path))

    def test_repeated_snapshots_and_refresh_failure_then_recovery(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.fixture(root)
            db = root / '.secondbrain/vault.fts5.db'
            (root / 'brain/note.md').write_text('firsttoken')
            self.assertEqual(self.finish(self.launch(root))[0], 0)
            with sqlite3.connect(db) as conn:
                conn.execute('CREATE TABLE revisions(id INTEGER PRIMARY KEY, value TEXT)')
                conn.execute('INSERT INTO revisions VALUES (1, ?)', ('private history',))
            for value in ('secondtoken', 'thirdtoken'):
                (root / 'brain/note.md').write_text(value)
                (root / 'brain/bad.md').symlink_to(root / 'missing')
                rc, out, err = self.finish(self.launch(root))
                self.assertEqual(rc, 4, err)
                self.assertIn('"snapshot":"committed"', out)
                self.assertIn('"retrieval":"failed"', out)
                self.assertIn('freshness is NOT confirmed', err)
                self.assertEqual(self.git(root, 'show', 'HEAD:brain/note.md'), value)
                with sqlite3.connect(db) as conn:
                    self.assertIn('firsttoken', conn.execute("SELECT content FROM vault WHERE path='brain/note.md'").fetchone()[0])
                (root / 'brain/bad.md').unlink()
            # No new canonical work on the next run still triggers refresh.
            rc, out, err = self.finish(self.launch(root))
            self.assertEqual(rc, 0, err)
            with sqlite3.connect(db) as conn:
                self.assertEqual(conn.execute("SELECT content FROM vault WHERE path='brain/note.md'").fetchone()[0], 'thirdtoken')
                self.assertEqual(conn.execute('SELECT value FROM revisions').fetchone()[0], 'private history')
            self.assertFalse((root / 'maintenance-called').exists())

    def test_staged_ci_policy_and_snapshot_only(self):
        for ci in (0, 1, 2, 7):
            for staged in (False, True):
                with self.subTest(ci=ci, staged=staged), tempfile.TemporaryDirectory() as temp:
                    root = Path(temp); self.fixture(root, ci)
                    head = self.git(root, 'rev-parse', 'HEAD')
                    if staged:
                        (root / 'staged.txt').write_text('owned'); self.git(root, 'add', 'staged.txt')
                    for value in ('firsttoken', 'secondtoken'):
                        (root / 'brain/note.md').write_text(value)
                        rc, out, err = self.finish(self.launch(root))
                        if staged:
                            self.assertEqual(rc, 0, err)
                            self.assertEqual(self.git(root, 'rev-parse', 'HEAD'), head)
                            self.assertEqual(self.git(root, 'diff', '--cached', '--name-only'), 'staged.txt')
                        elif ci in (0, 1):
                            self.assertEqual(rc, 0, err)
                            self.assertEqual(self.git(root, 'show', 'HEAD:brain/note.md'), value)
                        else:
                            self.assertEqual(rc, 2, err)
                            self.assertEqual(self.git(root, 'rev-parse', 'HEAD'), head)
                            self.assertEqual(self.git(root, 'diff', '--cached', '--name-only'), '')
                    self.assertFalse((root / 'maintenance-called').exists())

    def gate_ci(self, root):
        p = root / 'execution/ci-validate.sh'
        p.write_text('#!/bin/sh\ntouch .gate/ci-start\nwhile [ ! -f .gate/release ]; do sleep 0.02; done\nexit 0\n')
        self.git(root, 'add', '-A'); self.git(root, 'commit', '-qm', 'gate fixture')

    def test_store_update_blocks_during_ci_to_snapshot_then_indexes_newer_write(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.fixture(root); self.gate_ci(root)
            note = root / 'brain/note.md'; note.write_text('snapshot-token')
            sync = self.launch(root); self.wait_for(root / '.gate/ci-start')
            driver = 'import sys;sys.path.insert(0,sys.argv[1]);import store;from pathlib import Path;r=sys.argv[2];Path(r,".gate/store-start").touch();store.update_note(r,"brain/note.md",store.note_revision(str(Path(r,"brain/note.md"))),content="after-snapshot-token");Path(r,".gate/store-done").touch()'
            writer = subprocess.Popen([sys.executable, '-c', driver, str(EXEC), str(root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                self.wait_for(root / '.gate/store-start'); time.sleep(.1)
                self.assertFalse((root / '.gate/store-done').exists())
                self.assertEqual(note.read_text(), 'snapshot-token')
                (root / '.gate/release').touch()
                self.assertEqual(self.finish(sync)[0], 0)
                self.assertEqual(self.finish(writer)[0], 0)
                self.assertEqual(self.git(root, 'show', 'HEAD:brain/note.md'), 'snapshot-token')
                self.assertEqual(note.read_text(), 'after-snapshot-token\n')
                with sqlite3.connect(root / '.secondbrain/vault.fts5.db') as conn:
                    self.assertEqual(conn.execute("SELECT content FROM vault WHERE path='brain/note.md'").fetchone()[0], 'after-snapshot-token\n')
            finally:
                (root / '.gate/release').touch()
                for proc in (sync, writer):
                    if proc.poll() is None: proc.kill(); proc.communicate()

    def test_real_clean_waits_until_sync_snapshot_completed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.fixture(root); self.gate_ci(root)
            ghost = root / 'ghost.txt'; ghost.touch()
            sync = self.launch(root); self.wait_for(root / '.gate/ci-start')
            clean = self.launch(root, 'clean-vault.sh')
            try:
                time.sleep(.15); self.assertIsNone(clean.poll()); self.assertTrue(ghost.exists())
                (root / '.gate/release').touch()
                self.assertEqual(self.finish(sync)[0], 0)
                self.assertEqual(self.finish(clean)[0], 0)
                self.assertFalse(ghost.exists())
                self.assertEqual(self.git(root, 'show', 'HEAD:ghost.txt'), '')
            finally:
                (root / '.gate/release').touch()
                for proc in (sync, clean):
                    if proc.poll() is None: proc.kill(); proc.communicate()

    def test_active_clean_and_killed_supervisor_keep_shared_exclusion(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.fixture(root); (root / '.work').mkdir()
            # Real clean's fold child is held after canonical cleanup.
            fold = root / 'execution/fold.py'
            fold.write_text('from pathlib import Path;import os,time\nr=Path(os.environ["SECOND_BRAIN_DIR"]);(r/".gate/fold-start").touch()\nwhile not (r/".gate/release").exists():time.sleep(.02)\n')
            clean = self.launch(root, 'clean-vault.sh')
            self.wait_for(root / '.gate/fold-start')
            sync = self.launch(root)
            try:
                time.sleep(.1); self.assertIsNone(sync.poll())
                # Popen execs supervisor. Its death must not drop the inherited
                # lock while the running shell/fold child still owns it.
                clean.kill(); clean.wait()
                time.sleep(.1); self.assertIsNone(sync.poll())
                (root / '.gate/release').touch()
                self.assertEqual(self.finish(sync)[0], 0)
                self.assertTrue((root / '.secondbrain/write.lock').exists())
            finally:
                (root / '.gate/release').touch()
                for proc in (clean, sync):
                    if proc.poll() is None: proc.kill(); proc.wait()
                    if proc.stdout: proc.stdout.close()
                    if proc.stderr: proc.stderr.close()

    def test_stale_graph_gate_recovers_after_canonical_fix(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.fixture(root)
            note = root / 'brain/note.md'
            note.write_text('---\nlinks:\n  - target: brain/missing.md\n    rel: references\n---\nstale edge')
            subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(root)], check=True, capture_output=True)
            # Gate uses actual indexed graph state, not a constant exit stub.
            gate = root / 'execution/ci-validate.sh'
            gate.write_text('#!/bin/sh\npython3 - <<\'PYGATE\'\nimport sqlite3\nc=sqlite3.connect(".secondbrain/vault.fts5.db")\nmissing=c.execute("SELECT count(*) FROM edges WHERE target_path NOT IN (SELECT path FROM nodes)").fetchone()[0]\nraise SystemExit(2 if missing else 0)\nPYGATE\n')
            self.git(root, 'add', '-A'); self.git(root, 'commit', '-qm', 'stale graph fixture')
            note.write_text('fixed canonical note')
            rc, out, err = self.finish(self.launch(root))
            self.assertEqual(rc, 0, err)
            self.assertEqual(self.git(root, 'show', 'HEAD:brain/note.md'), 'fixed canonical note')
            with sqlite3.connect(root / '.secondbrain/vault.fts5.db') as conn:
                self.assertEqual(conn.execute('SELECT count(*) FROM edges').fetchone()[0], 0)
            self.assertIn('"retrieval":"ok"', out)

    def test_degraded_refresh_code_only_after_verified_snapshot_not_ci_failure(self):
        for ci in (0, 2):
            with self.subTest(ci=ci), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); self.fixture(root, ci)
                subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(root)], check=True, capture_output=True)
                (root / 'brain/note.md').write_text('new snapshot')
                (root / 'brain/bad.md').symlink_to(root / 'absent')
                head = self.git(root, 'rev-parse', 'HEAD')
                rc, out, err = self.finish(self.launch(root))
                self.assertIn('freshness is NOT confirmed', err)
                if ci == 0:
                    self.assertEqual(rc, 4, err)
                    self.assertNotEqual(self.git(root, 'rev-parse', 'HEAD'), head)
                    self.assertIn('"snapshot":"committed"', out)
                    # No new canonical work: existing snapshot verified, degraded
                    # refresh remains machine readable instead of false freshness.
                    rc, out, err = self.finish(self.launch(root))
                    self.assertEqual(rc, 4, err)
                    self.assertIn('"snapshot":"unchanged"', out)
                else:
                    self.assertEqual(rc, 2, err)
                    self.assertEqual(self.git(root, 'rev-parse', 'HEAD'), head)
                    self.assertIn('"snapshot":"refused"', out)


if __name__ == '__main__':
    unittest.main()
