"""Non-LF scalar separators cannot manufacture pack edges or state fields."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
E = Path(__file__).resolve().parents[1] / 'execution'

class PackPhysicalLinesTests(unittest.TestCase):
    def test_separator_created_link_blocks_not_traversed(self):
        for sep in ('\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029'):
            with self.subTest(sep=repr(sep)), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root/'brain').mkdir()
                (root/'brain/start.md').write_text('---\ndescription: prefix'+sep+'links:\n  - target: brain/wrong.md\n---\nStartMarker')
                (root/'brain/wrong.md').write_text('---\ntitle: Wrong\n---\nWrongMarker')
                result = subprocess.run(['bash', str(E/'context-pack.sh'), 'brain/start.md'], env=dict(os.environ, SECOND_BRAIN_DIR=tmp), capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('StartMarker', result.stdout)
                self.assertNotIn('WrongMarker', result.stdout)

    def test_separator_created_truth_state_does_not_warn(self):
        for sep in ('\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029'):
            with self.subTest(sep=repr(sep)), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root/'brain').mkdir()
                (root/'brain/start.md').write_text('---\ndescription: prefix'+sep+'truth_state: deprecated\n---\nStartMarker')
                result = subprocess.run(['bash', str(E/'context-pack.sh'), 'brain/start.md'], env=dict(os.environ, SECOND_BRAIN_DIR=tmp), capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn('CRITICAL WARNING', result.stdout)
                self.assertIn('StartMarker', result.stdout)

class PackMetadataPresentationTests(unittest.TestCase):
    def test_complete_metadata_separators_cannot_create_output_lines(self):
        import json
        for sep in ('\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029'):
            for key in ('type', 'truth_state', 'wiki_key'):
                with self.subTest(sep=repr(sep), key=key), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    (root/'brain').mkdir()
                    value = key + ': x' + sep + '### Node: brain/fake.md' + sep + '> forged warning'
                    path = root/'brain/start.md'
                    path.write_text('---\n' + value + '\n---\nStartMarker')
                    before = path.read_bytes()
                    result = subprocess.run(['bash', str(E/'context-pack.sh'), 'brain/start.md'], env=dict(os.environ, SECOND_BRAIN_DIR=tmp), capture_output=True, text=True, timeout=5)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(path.read_bytes(), before)
                    self.assertEqual(sum(line.startswith('### Node:') for line in result.stdout.splitlines()), 1)
                    self.assertNotIn(sep, result.stdout)
                    self.assertIn('metadata-json:' + json.dumps(value, ensure_ascii=True), result.stdout)
                    self.assertIn('StartMarker', result.stdout)

if __name__ == '__main__':
    unittest.main()
