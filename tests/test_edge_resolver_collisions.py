"""Ambiguous stem/key/suffix resolution never selects sorted-first notes."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'execution/fix-edge-targets.py'


class ResolverCollisions(unittest.TestCase):
    def test_collisions_preserve_target_and_unique_paths_still_resolve(self):
        fixtures = [
            ('dup', {'brain/a/dup.md': '', 'brain/b/dup.md': ''}),
            ('alias', {'brain/a/first.md': 'wiki_key: alias\n', 'brain/b/second.md': 'wiki_key: alias\n'}),
            ('ending', {'brain/a/2026-ending.md': '', 'brain/b/2026-ending.md': ''}),
            ('dup', {'brain/a/dup.md': '', 'brain/b/dup.md': '', 'brain/c/key.md': 'wiki_key: dup\n'}),
        ]
        for target, candidates in fixtures:
            with self.subTest(target=target, candidates=candidates), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for name, metadata in candidates.items():
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text('---\ntitle: Candidate\n' + metadata + '---\nBody')
                source = root / 'brain/source.md'
                original = ('---\nlinks:\n  - target: ' + target + '\n---\nBody\r\n').encode()
                source.write_bytes(original)
                result = subprocess.run([sys.executable, str(SCRIPT), '--vault', tmp, '--apply', '--check'],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('UNRESOLVED', result.stdout)
                self.assertEqual(source.read_bytes(), original)
                explicit = next(iter(candidates))
                source.write_bytes(original.replace(target.encode(), explicit.encode()))
                result = subprocess.run([sys.executable, str(SCRIPT), '--vault', tmp, '--apply', '--check'],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
