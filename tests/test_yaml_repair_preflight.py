"""YAML repair preflight refuses unsupported batches before any writes."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'execution/fix-yaml-frontmatter.py'
GOOD_REPAIR = b'---\nlinks:   - target: target\n    rel: related_to\n[]\ntitle: Sample\n---\nBody\r\n'


class YAMLPreflight(unittest.TestCase):
    def test_semantic_and_unrepairable_batches_refused(self):
        for metadata in ('title: A\ntitle: B', 'null', '~', 'false', '[]',
                         'title: &name A\nother: *name', 'title: [unclosed',
                         'title: Source\nlinks:   - target: target\n    rel: related_to\n[]\ntitle: Duplicate',
                         '1: numeric key'):
            for mode in ([], ['--check'], ['--apply']):
                with self.subTest(metadata=metadata, mode=mode), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    notes = root / 'brain/notes'
                    notes.mkdir(parents=True)
                    (notes / 'a-fixable.md').write_bytes(GOOD_REPAIR)
                    (notes / 'z-unsupported.md').write_bytes(('---\n' + metadata + '\n---\nBody\r\n').encode())
                    before = {p: p.read_bytes() for p in notes.iterdir()}
                    result = subprocess.run([sys.executable, str(SCRIPT), '--vault', tmp, *mode],
                                            env={**os.environ, 'SECOND_BRAIN_DIR': tmp}, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertIn('z-unsupported.md', result.stderr)
                    self.assertIn('no files written', result.stderr)
                    self.assertNotIn('Traceback', result.stderr)
                    self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_empty_comment_and_mapping_metadata_still_supported(self):
        for metadata in ('', ' ', '# comment', 'title: Valid', 'links: []'):
            with self.subTest(metadata=metadata), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                notes = root / 'brain/notes'
                notes.mkdir(parents=True)
                note = notes / 'unchanged.md'
                original = ('---\n' + metadata + '\n---\nBody\r\n').encode()
                note.write_bytes(original)
                result = subprocess.run([sys.executable, str(SCRIPT), '--vault', tmp, '--apply'],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(note.read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
