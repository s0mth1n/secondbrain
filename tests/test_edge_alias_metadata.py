"""Only semantic opening metadata supplies wiki-key aliases."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'execution/fix-edge-targets.py'


class AliasMetadata(unittest.TestCase):
    def run_fixture(self, candidate, target='desired'):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        notes = root / 'brain/notes'
        notes.mkdir(parents=True)
        (notes / 'candidate.md').write_text(candidate)
        source = notes / 'source.md'
        original = ('---\nlinks:\n  - target: "' + target + '"\n---\nBody\r\n').encode()
        source.write_bytes(original)
        result = subprocess.run([sys.executable, str(SCRIPT), '--vault', str(root), '--apply', '--check'],
                                capture_output=True, text=True)
        return result, source.read_bytes(), original

    def test_body_examples_never_supply_alias(self):
        for candidate in ('# Plain\nwiki_key: desired\n',
                          '---\ntitle: Candidate\n---\nwiki_key: desired\n',
                          '---\nexample: |\n  wiki_key: desired\n---\nBody'):
            with self.subTest(candidate=candidate):
                result, changed, original = self.run_fixture(candidate)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('UNRESOLVED', result.stdout)
                self.assertEqual(changed, original)

    def test_valid_quoted_and_escaped_metadata_aliases(self):
        for scalar, target in (('"desired" # comment', 'desired'),
                               ('"de\\u0073ired"', 'desired'),
                               ("'desired value'", 'desired value')):
            with self.subTest(scalar=scalar):
                result, changed, original = self.run_fixture('---\nwiki_key: ' + scalar + '\n---\nBody', target)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(b'brain/notes/candidate.md', changed)

    def test_unsupported_metadata_or_alias_type_refuses(self):
        for metadata in ('wiki_key: true', 'wiki_key: 1', 'wiki_key: []',
                         'wiki_key: ""', 'wiki_key: desired\nwiki_key: other',
                         'wiki_key: &key desired', 'wiki_key: [bad'):
            with self.subTest(metadata=metadata):
                result, changed, original = self.run_fixture('---\n' + metadata + '\n---\nBody')
                self.assertEqual(result.returncode, 1)
                self.assertIn('candidate.md', result.stderr)
                self.assertNotIn('Traceback', result.stderr)
                self.assertEqual(changed, original)


if __name__ == '__main__':
    unittest.main()
