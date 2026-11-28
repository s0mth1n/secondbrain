"""Suggestions share the indexer's bounded existing body-wiki matcher."""
import importlib.util
import itertools
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
E = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(E))
spec = importlib.util.spec_from_file_location('bounded_suggest', E/'suggest-links.py')
suggest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(suggest)

class SuggestBoundedWikiTests(unittest.TestCase):
    def test_exhaustive_short_body_target_identity_matches_legacy(self):
        for size in range(8):
            for chars in itertools.product('[a]#|', repeat=size):
                body = ''.join(chars)
                expected = set()
                for target in re.findall(r'\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]+)?\]\]', body):
                    target = target.strip()
                    expected.add(os.path.basename(target)[:-3] if target.endswith('.md') else os.path.basename(target))
                self.assertEqual(suggest.extract_existing_links(body), expected, body)

    def test_actual_suggest_cli_opening_only_body_completes_without_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            d = root/'brain/notes'
            d.mkdir(parents=True)
            (d/'source.md').write_text('---\ntitle: Quartz source\n---\n'+'['*100000)
            (d/'target.md').write_text('---\ntitle: Quartz target\n---\nEvidence')
            env = dict(os.environ, SECOND_BRAIN_DIR=tmp)
            subprocess.run([sys.executable, str(E/'indexer.py'), '--rebuild', tmp], check=True, capture_output=True, env=env, timeout=10)
            before = {str(p):p.read_bytes() for p in root.rglob('*') if p.is_file()}
            result = subprocess.run([sys.executable, str(E/'suggest-links.py'), 'brain/notes/source.md'], capture_output=True, text=True, env=env, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('[[target]]', result.stdout)
            self.assertEqual({str(p):p.read_bytes() for p in root.rglob('*') if p.is_file()}, before)

if __name__ == '__main__':
    unittest.main()
