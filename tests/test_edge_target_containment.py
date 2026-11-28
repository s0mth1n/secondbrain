"""External and noncanonical targets must not pass as vault-relative files."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'execution/fix-edge-targets.py'


class TargetContainment(unittest.TestCase):
    def test_unsafe_explicit_paths_unresolved_and_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vault = root / 'vault'
            notes = vault / 'brain/notes'
            notes.mkdir(parents=True)
            outside = root / 'outside.md'
            outside.write_bytes(b'# Outside\n')
            (notes / 'target.md').write_bytes(b'---\ntitle: Target\n---\nBody')
            (vault / 'shortcut.md').symlink_to(outside)
            (vault / 'inside-link.md').symlink_to(notes / 'target.md')
            (vault / 'linked-dir').symlink_to(notes, target_is_directory=True)
            for target in ('../outside.md', str(outside), 'brain/notes/../notes/target.md',
                           './brain/notes/target.md', 'brain//notes/target.md',
                           'shortcut.md', 'inside-link.md', 'linked-dir/target.md'):
                for mode in (['--check'], ['--apply', '--check']):
                    with self.subTest(target=target, mode=mode):
                        source = notes / 'source.md'
                        raw = ('---\nlinks:\n  - target: "' + target + '"\n---\nBody\r\n').encode()
                        source.write_bytes(raw)
                        result = subprocess.run([sys.executable, str(SCRIPT), '--vault', str(vault), *mode], capture_output=True, text=True)
                        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                        self.assertIn('UNRESOLVED', result.stdout)
                        self.assertEqual(source.read_bytes(), raw)
                        self.assertEqual(outside.read_bytes(), b'# Outside\n')
                        self.assertNotIn('Traceback', result.stderr)


if __name__ == '__main__':
    unittest.main()
