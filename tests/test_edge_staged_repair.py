"""Edge-target repair uses the same restrictive staged writer as YAML repair."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'execution/fix-edge-targets.py'


class EdgeStaging(unittest.TestCase):
    def test_unreadable_lookup_note_refuses_all_modes_without_traceback(self):
        for location in ('brain/notes', 'context/projects'):
            for mode in ([], ['--check'], ['--apply']):
                with self.subTest(location=location, mode=mode), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    notes = root / 'brain/notes'
                    notes.mkdir(parents=True)
                    (notes / 'target.md').write_text('---\ntitle: Target\n---\nBody')
                    source = notes / 'source.md'
                    original = b'---\nlinks:\n  - target: target\n---\nBody\r\n'
                    source.write_bytes(original)
                    unreadable = root / location / 'unreadable.md'
                    unreadable.parent.mkdir(parents=True, exist_ok=True)
                    unreadable.write_bytes(b'---\nwiki_key: unknown\n---\nBody')
                    unreadable.chmod(0o000)
                    try:
                        result = subprocess.run([sys.executable, str(SCRIPT), '--vault', tmp, *mode],
                                                capture_output=True, text=True)
                    finally:
                        unreadable.chmod(0o600)
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertIn(str(unreadable.relative_to(root)), result.stderr)
                    self.assertIn('Cannot load note', result.stderr)
                    self.assertNotIn('Traceback', result.stderr)
                    self.assertEqual(source.read_bytes(), original)
                    self.assertFalse(list(root.rglob('.sb-repair-*')))

    def test_restricted_later_note_refuses_all_replacements(self):
        for shape in ('readonly', 'hardlink', 'xattr'):
            with self.subTest(shape=shape), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                notes = root / 'brain/notes'
                notes.mkdir(parents=True)
                (notes / 'target.md').write_text('---\ntitle: Target\n---\nBody')
                for name in ('a.md', 'z.md'):
                    (notes / name).write_bytes(b'---\nlinks:\n  - target: target # keep\n---\nBody\r\n')
                last = notes / 'z.md'
                if shape == 'readonly':
                    last.chmod(0o444)
                elif shape == 'hardlink':
                    os.link(last, root / 'alias.md')
                else:
                    os.setxattr(last, 'user.test-repair', b'keep')
                before = {p: p.read_bytes() for p in notes.iterdir()}
                result = subprocess.run([sys.executable, str(SCRIPT), '--vault', tmp, '--apply'],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('z.md', result.stderr)
                self.assertNotIn('Traceback', result.stderr)
                self.assertNotIn('  WROTE ', result.stdout)
                self.assertEqual({p: p.read_bytes() for p in before}, before)
                self.assertFalse(list(root.rglob('.sb-repair-*')))


if __name__ == '__main__':
    unittest.main()
