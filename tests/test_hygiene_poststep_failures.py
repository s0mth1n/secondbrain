"""Poststep failure must not become hygiene success or auto-commit."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class HygienePoststepFailures(unittest.TestCase):
    def shell(self, script, root, *args):
        return subprocess.run(['bash', str(EXEC / script), *args], env={**os.environ, 'SECOND_BRAIN_DIR': str(root)}, capture_output=True, text=True, timeout=4)

    def test_actual_hygiene_propagates_fold_or_catalog_failure(self):
        for failed in ('fold', 'compile-index'):
            with self.subTest(failed=failed), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); (root / 'execution').mkdir(); (root / '.work').mkdir()
                (root / 'ghost.txt').touch()
                for name in ('fold', 'compile-index'):
                    body = 'raise SystemExit(7)\n' if name == failed else 'from pathlib import Path\nimport os\nPath(os.environ["SECOND_BRAIN_DIR"],"'+name+'-called").write_text("yes")\n'
                    (root / 'execution' / (name + '.py')).write_text(body)
                result = self.shell('clean-vault.sh', root)
                self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
                self.assertNotIn('Vault hygiene completed', result.stdout)
                self.assertNotIn('BOOT_INDEX.md regenerated', result.stdout)
                self.assertIn('earlier hygiene changes may remain', result.stderr)
                self.assertFalse((root / 'ghost.txt').exists())
                if failed == 'fold': self.assertFalse((root / 'compile-index-called').exists())
                else: self.assertTrue((root / 'fold-called').exists())

    def git(self, root, *args):
        return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()



if __name__ == '__main__':
    unittest.main()
