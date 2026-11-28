"""Both repair planners read a single regular no-follow source snapshot."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class RepairSourceLeaves(unittest.TestCase):
    def test_yaml_fifo_and_symlink_sources_refuse_bounded(self):
        for shape in ('fifo', 'symlink', 'directory'):
            for mode in ([], ['--check'], ['--apply']):
                with self.subTest(shape=shape, mode=mode), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    notes = root / 'brain/notes'
                    notes.mkdir(parents=True)
                    ordinary = notes / 'ordinary.md'
                    raw = b'---\nlinks:   - target: target\n    rel: related_to\n[]\n---\nBody\r\n'
                    ordinary.write_bytes(raw)
                    bad = notes / 'bad.md'
                    outside = root / 'external'
                    outside.write_bytes(b'outside bytes')
                    if shape == 'fifo':
                        os.mkfifo(bad)
                    elif shape == 'symlink':
                        bad.symlink_to(outside)
                    else:
                        bad.mkdir()
                    result = subprocess.run([sys.executable, str(EXEC / 'fix-yaml-frontmatter.py'), '--vault', tmp, *mode], capture_output=True, text=True, timeout=3)
                    self.assertEqual(result.returncode, 1)
                    self.assertIn('bad.md', result.stderr)
                    self.assertNotIn('Traceback', result.stderr)
                    self.assertEqual(ordinary.read_bytes(), raw)
                    self.assertEqual(outside.read_bytes(), b'outside bytes')

    def test_omitted_lookup_symlink_has_path_notice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'brain').mkdir()
            (root / 'outside.md').symlink_to('/nonexistent/synthetic-target')
            result = subprocess.run([sys.executable, str(EXEC / 'fix-edge-targets.py'), '--vault', tmp, '--check'], capture_output=True, text=True, timeout=3)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('[OMIT] Symlink lookup note: outside.md', result.stderr)


if __name__ == '__main__':
    unittest.main()
