"""Actual hygiene shell handles index read failure without misleading completion."""
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class HygieneIndexReads(unittest.TestCase):
    def setup_vault(self, root):
        notes = root / 'brain'; notes.mkdir()
        old = notes / 'old.md'; old.write_text('oldtoken')
        projects = root / 'context/projects'; projects.mkdir(parents=True)
        for name in ('a.md', 'duplicate.md'): (projects / name).write_text('same capsule')
        subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(root)], capture_output=True, check=True)
        ghost = root / 'ghost.txt'; ghost.touch()
        return old, projects, ghost

    def rows(self, root):
        with sqlite3.connect(root / '.secondbrain/vault.fts5.db') as conn:
            return (conn.execute('SELECT path,content FROM vault ORDER BY path').fetchall(), conn.execute('SELECT * FROM nodes ORDER BY path').fetchall())

    def run_shell(self, root, dry=False, extra_env=None):
        return subprocess.run(['bash', str(EXEC / 'clean-vault.sh')] + (['--dry-run'] if dry else []), env={**os.environ, 'SECOND_BRAIN_DIR': str(root), **(extra_env or {})}, capture_output=True, text=True, timeout=4)

    def test_dangling_link_refuses_before_cleanup_apply_and_dryrun(self):
        for dry in (False, True):
            with self.subTest(dry=dry), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); old, projects, ghost = self.setup_vault(root)
                prior = self.rows(root)
                (root / 'brain/dangling.md').symlink_to(root / 'missing-target')
                result = self.run_shell(root, dry)
                self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
                self.assertIn('dangling.md', result.stderr)
                self.assertNotIn('Traceback', result.stderr)
                self.assertNotIn('Vault hygiene completed', result.stdout)
                self.assertTrue(ghost.exists())
                self.assertFalse((projects / 'duplicate.md').is_symlink())
                self.assertEqual((projects / 'duplicate.md').read_text(), 'same capsule')
                self.assertEqual(self.rows(root), prior)

    def test_later_read_failure_rolls_back_pending_heal_but_not_cleanup(self):
        for delete_pending in (False, True):
            self.later_failure(delete_pending)

    def later_failure(self, delete_pending):
        with self.subTest(delete_pending=delete_pending), tempfile.TemporaryDirectory() as temp:
            root = Path(temp); old, projects, ghost = self.setup_vault(root)
            prior = self.rows(root)
            if delete_pending: old.unlink()
            for name in ('a.md', 'b.md'): (root / 'brain' / name).write_text('newtoken')
            inject = root / '.inject'; inject.mkdir()
            (inject / 'sitecustomize.py').write_text('import indexer\nfrom pathlib import Path\nreal=indexer.read_index_text\ncounts={}\ndef read(path,limit):\n    if limit==500_000 and Path(path).name=="b.md":\n        counts[path]=counts.get(path,0)+1\n        if counts[path]==2: raise indexer.IndexReadError("injected later b.md failure")\n    return real(path,limit)\nindexer.read_index_text=read\n')
            result = self.run_shell(root, extra_env={'PYTHONPATH': str(inject) + os.pathsep + str(EXEC)})
            self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
            self.assertIn('b.md', result.stderr)
            self.assertNotIn('Traceback', result.stderr)
            self.assertIn('Indexing missing', result.stdout)
            self.assertNotIn('Vault hygiene completed', result.stdout)
            self.assertEqual(self.rows(root), prior)
            self.assertFalse(ghost.exists(), 'canonical cleanup intentionally not rolled back')
            self.assertTrue((projects / 'duplicate.md').is_symlink())


if __name__ == '__main__':
    unittest.main()
