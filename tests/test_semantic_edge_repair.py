"""Semantic targets, not regex matches in arbitrary metadata text."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import yaml

SCRIPT = Path(__file__).resolve().parents[1] / 'execution/fix-edge-targets.py'


class SemanticEdges(unittest.TestCase):
    def run_case(self, metadata):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        notes = root / 'brain/notes'
        notes.mkdir(parents=True)
        (notes / 'target.md').write_bytes(b'---\ntitle: Target\n---\nBody')
        path = notes / 'source.md'
        original = ('---\n' + metadata + '\n---\nBody\r\n').encode()
        path.write_bytes(original)
        result = subprocess.run([sys.executable, str(SCRIPT), '--vault', str(root), '--apply'],
                                capture_output=True, text=True, env={**os.environ, 'SECOND_BRAIN_DIR': str(root)})
        return result, original, path.read_bytes()

    def test_missing_yaml_dependency_refuses_without_traceback(self):
        result = subprocess.run([sys.executable, '-S', str(SCRIPT), '--help'],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('PyYAML is required', result.stderr)
        self.assertNotIn('Traceback', result.stderr)

    def test_empty_comment_only_metadata_is_noop(self):
        for metadata in ('', ' ', '\n', '# comment', '\n # comment\n  '):
            with self.subTest(metadata=metadata):
                result, original, changed = self.run_case(metadata)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(changed, original)

    def test_explicit_null_and_scalar_metadata_still_refused(self):
        for metadata in ('null', '~', 'Null', 'NULL', 'false', '0', '""',
                         'null # comment', '...'):
            with self.subTest(metadata=metadata):
                result, original, changed = self.run_case(metadata)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual(changed, original)
                self.assertIn('[SKIP]', result.stderr)

    def test_actual_links_only_and_comments_preserved(self):
        metadata = ('title: Source\nexample: |\n  - target: target\n'
                    'other:\n  - target: target\nlinks:\n  - target: "target" # keep comment\n'
                    '    rel: related_to')
        result, original, changed = self.run_case(metadata)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(b'"brain/notes/target.md" # keep comment', changed)
        expected = original.replace(b'"target" # keep comment', b'"brain/notes/target.md" # keep comment')
        self.assertEqual(changed, expected)

    def test_semantic_unsupported_shapes_refuse_unchanged(self):
        for metadata in ('- target: target', 'links: target', 'links: null',
                         'links:\n  - target', 'links:\n  - target: 123',
                         'links:\n  - target: true', 'links:\n  - target: [target]',
                         'links:\n  - target: target\n    target: other',
                         'links: []\nlinks:\n  - target: target',
                         'links:\n  - {target: target}',
                         'links: &items\n  - target: target',
                         'links:\n  - target: |\n      target', 'title: [bad',
                         'title: Source\n1: odd\nlinks:\n  - target: target'):
            with self.subTest(metadata=metadata):
                result, original, changed = self.run_case(metadata)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('[SKIP]', result.stderr)
                self.assertIn('source.md', result.stderr)
                self.assertNotIn('Traceback', result.stderr)
                self.assertEqual(changed, original)

    def test_escaped_quoted_target_decoded_semantically(self):
        result, original, changed = self.run_case('links:\n  - target: "tar\\u0067et"\n    rel: related_to')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = yaml.safe_load(changed.decode().split('---\n')[1])
        self.assertEqual(data['links'][0]['target'], 'brain/notes/target.md')
        self.assertTrue(changed.endswith(b'Body\r\n'))


if __name__ == '__main__':
    unittest.main()
