"""Generated filename titles remain literal YAML strings."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
import yaml

SCRIPT = Path(os.environ.get('FIX_FRONTMATTER_SCRIPT', str(Path(__file__).resolve().parents[1] / 'execution/fix-frontmatter.sh')))

class FrontmatterTitleEscapeTests(unittest.TestCase):
    def test_quote_backslash_and_combination_titles_parse_literally(self):
        for stem, expected in [('say-"hello"', 'Say "hello"'), (r'path-\gamma', r'Path \gamma'), (r'path-\alpha', r'Path \alpha'), (r'path-\"quoted"', r'Path \"quoted"'), ('ends-\\', 'Ends \\')]:
            with self.subTest(stem=stem), tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / (stem + '.md')
                p.write_bytes(b'Body\n')
                x = subprocess.run(['bash', str(SCRIPT), str(p)], capture_output=True, text=True, timeout=5)
                self.assertEqual(x.returncode, 0, x.stderr)
                raw = p.read_text()
                self.assertEqual(yaml.safe_load(raw.split('---', 2)[1])['title'], expected)
                self.assertTrue(raw.endswith('---\n\nBody\n'))
                before = p.read_bytes()
                x = subprocess.run(['bash', str(SCRIPT), str(p)], capture_output=True, text=True, timeout=5)
                self.assertEqual(x.returncode, 0, x.stderr)
                self.assertIn('0 fixed, 1 already', x.stdout)
                self.assertEqual(p.read_bytes(), before)

    def test_ordinary_apostrophe_punctuation_unicode_and_dry_run_controls(self):
        for stem, expected in [('ordinary-note', 'Ordinary Note'), ("o'brien", "O'brien"), ('colon:hash#', 'Colon:hash#'), ('café-你好', 'Café 你好'), ('2026-11-28-dated-note', 'Dated Note')]:
            with self.subTest(stem=stem), tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / (stem + '.md')
                p.write_bytes(b'Body\n')
                x = subprocess.run(['bash', str(SCRIPT), str(p), '--dry-run'], capture_output=True, text=True, timeout=5)
                self.assertEqual(x.returncode, 0, x.stderr)
                self.assertEqual(p.read_bytes(), b'Body\n')
                x = subprocess.run(['bash', str(SCRIPT), str(p)], capture_output=True, text=True, timeout=5)
                self.assertEqual(x.returncode, 0, x.stderr)
                raw = p.read_text()
                metadata = yaml.safe_load(raw.split('---', 2)[1])
                self.assertEqual(metadata['title'], expected)
                self.assertTrue(raw.splitlines()[1] == 'title: "' + expected + '"')
                self.assertEqual(metadata['provenance']['confidence'], 1.0)
                self.assertTrue(metadata['provenance']['verified'])
                self.assertTrue(raw.endswith('---\n\nBody\n'))

if __name__ == '__main__':
    unittest.main()
