"""Actual dry-run must skip the trailing roadmap writer as well as cleanup."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class HygieneDryFold(unittest.TestCase):
    def fixture(self, root):
        (root / 'execution').mkdir()
        shutil.copyfile(EXEC / 'fold.py', root / 'execution/fold.py')
        (root / '.work').mkdir()
        (root / '.work/todo.jsonl').write_text('{"id":"fixture","title":"Task","status":"todo"}\n')

    def run_shell(self, root, dry=True):
        return subprocess.run(['bash', str(EXEC / 'clean-vault.sh')] + (['--dry-run'] if dry else []), capture_output=True, text=True, env={**os.environ, 'SECOND_BRAIN_DIR': str(root)}, timeout=3)

    def test_dryrun_does_not_create_or_replace_roadmap(self):
        for existing in (False, True):
            with self.subTest(existing=existing), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); self.fixture(root)
                roadmap = root / 'docs/roadmap.md'
                if existing:
                    roadmap.parent.mkdir(); roadmap.write_bytes(b'  Retain exact\r\nmanual\r\n')
                result = self.run_shell(root)
                self.assertEqual(result.returncode, 0, result.stderr)
                if existing: self.assertEqual(roadmap.read_bytes(), b'  Retain exact\r\nmanual\r\n')
                else: self.assertFalse(roadmap.parent.exists())
                self.assertEqual((root / '.work/todo.jsonl').read_text(), '{"id":"fixture","title":"Task","status":"todo"}\n')

    def test_apply_still_folds_actual_tasks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.fixture(root)
            result = self.run_shell(root, dry=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('**Task**', (root / 'docs/roadmap.md').read_text())


if __name__ == '__main__':
    unittest.main()
