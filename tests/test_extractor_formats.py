"""Documented extractor format aliases work; invalid formats cannot report success."""
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'execution/extract-wikilinks.sh'


class ExtractorFormatTests(unittest.TestCase):
    def test_documented_aliases_match_existing_positional_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); note = root / 'note.md'
            note.write_text('[[target]]\n[[target#Heading|Label]]\n')
            for target in (note, root):
                for mode in ('simple', 'detailed', 'json', 'csv'):
                    with self.subTest(target=target.name, mode=mode):
                        a = subprocess.run(['bash', str(SCRIPT), str(target), mode], capture_output=True, text=True)
                        b = subprocess.run(['bash', str(SCRIPT), str(target), '--'+mode], capture_output=True, text=True)
                        self.assertEqual((a.returncode, b.returncode), (0, 0))
                        self.assertTrue(a.stdout)
                        self.assertEqual(b.stdout, a.stdout)
                        self.assertEqual((a.stderr, b.stderr), ('', ''))
            default = subprocess.run(['bash', str(SCRIPT), str(note)], capture_output=True, text=True)
            self.assertEqual(default.stdout, 'target\ntarget\n')

    def test_unknown_format_refuses_before_empty_scan_or_missing_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); empty = root/'empty.md'; empty.touch()
            for target in (root, empty, root/'missing'):
                for mode in ('--typo', 'unknown', ''):
                    with self.subTest(target=target.name, mode=mode):
                        result = subprocess.run(['bash', str(SCRIPT), str(target), mode], capture_output=True, text=True)
                        self.assertEqual(result.returncode, 2)
                        self.assertEqual(result.stdout, '')
                        self.assertIn('format', result.stderr.lower())


if __name__ == '__main__':
    unittest.main()
