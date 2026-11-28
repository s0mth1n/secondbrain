"""Duplicate-title audit retains non-ASCII letters, never infers identity."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
spec = importlib.util.spec_from_file_location('unicode_conflicts', EXEC / 'conflicts.py')
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)


class ConflictUnicodeTitleTests(unittest.TestCase):
    def test_unicode_words_marks_and_canonical_equivalence(self):
        self.assertEqual(c.normalize_title('हिंदी भाषा', 'brain/a.md'), 'हिंदी भाषा')
        self.assertEqual(c.normalize_title('東京 計画', 'brain/a.md'), '東京 計画')
        self.assertNotEqual(c.normalize_title('東京', 'brain/a.md'), c.normalize_title('大阪', 'brain/b.md'))
        self.assertEqual(c.normalize_title('Cafe\u0301', 'brain/a.md'), c.normalize_title('CAFÉ', 'brain/b.md'))
        self.assertNotEqual(c.normalize_title('café', 'brain/a.md'), c.normalize_title('cafe', 'brain/b.md'))

    def test_ascii_compatibility_and_no_new_compatibility_or_transliteration_folding(self):
        for title, path, expected in [('Deploy: Rust_v2!', 'brain/a.md', 'deploy rust v2'),
                                      ('', 'brain/2026-11-26-Deploy-Plan.md', 'deploy plan'),
                                      ('  A  B ', 'brain/a.md', 'a b'), ('!!!', 'brain/a.md', '')]:
            self.assertEqual(c.normalize_title(title, path), expected)
        self.assertNotEqual(c.normalize_title('Ｒｕｓｔ', 'brain/a.md'), c.normalize_title('Rust', 'brain/b.md'))

    def test_actual_index_cli_no_false_unicode_or_empty_duplicates_retains_real_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            titles = ['東京', '大阪', 'हिंदी भाषा', 'मराठी भाषा', '!!!', '???', 'Café', 'Cafe\u0301']
            for i, title in enumerate(titles):
                p = root / f'brain/notes/n{i}.md'; p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text('---\ntitle: ' + title + '\ntruth_state: active\n---\nDifferent source text ' + str(i))
            subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp], check=True, capture_output=True)
            db = root / '.secondbrain/vault.fts5.db'; before = db.read_bytes()
            result = subprocess.run([sys.executable, str(EXEC / 'conflicts.py'), '--vault', tmp, '--json'],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            data = json.loads(result.stdout)
            self.assertEqual(data['errors'], [])
            self.assertEqual(len(data['warnings']), 1, data)
            self.assertIn("duplicate active title 'café'", data['warnings'][0])
            self.assertIn('brain/notes/n6.md', data['warnings'][0])
            self.assertIn('brain/notes/n7.md', data['warnings'][0])
            self.assertEqual(db.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
