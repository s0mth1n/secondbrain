"""Lookup leaves cannot be FIFOs/devices or symlink-driven external reads."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'execution/fix-edge-targets.py'


class LookupLeafSafety(unittest.TestCase):
    def test_fifo_refuses_without_hanging_or_writing(self):
        for location in ('blocked.md', 'brain/notes/blocked.md'):
            with self.subTest(location=location), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                notes = root / 'brain/notes'
                notes.mkdir(parents=True)
                source = notes / 'source.md'
                raw = b'---\nlinks:\n  - target: target\n---\nBody'
                source.write_bytes(raw)
                os.mkfifo(root / location)
                result = subprocess.run([sys.executable, str(SCRIPT), '--vault', tmp, '--apply'], capture_output=True, text=True, timeout=3)
                self.assertEqual(result.returncode, 1)
                self.assertIn('not a regular file', result.stderr)
                self.assertNotIn('Traceback', result.stderr)
                self.assertEqual(source.read_bytes(), raw)

    def test_outside_symlink_lookup_does_not_read_invalid_external_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vault = root / 'vault'
            notes = vault / 'brain/notes'
            notes.mkdir(parents=True)
            outside = root / 'private.md'
            outside.write_bytes(b'\xff')
            (vault / 'symlink.md').symlink_to(outside)
            source = notes / 'source.md'
            raw = b'---\nlinks:\n  - target: symlink\n---\nBody'
            source.write_bytes(raw)
            result = subprocess.run([sys.executable, str(SCRIPT), '--vault', str(vault), '--apply', '--check'], capture_output=True, text=True, timeout=3)
            self.assertEqual(result.returncode, 1)
            self.assertIn('UNRESOLVED', result.stdout)
            self.assertNotIn('UTF', result.stderr)
            self.assertEqual(outside.read_bytes(), b'\xff')
            self.assertEqual(source.read_bytes(), raw)


if __name__ == '__main__':
    unittest.main()
