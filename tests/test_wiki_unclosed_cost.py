"""Unfinished wiki edits without any closing pair cannot contain wiki edges."""
from pathlib import Path
import subprocess
import sys
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import indexer


class WikiUnclosedCostTests(unittest.TestCase):
    def test_long_unclosed_edit_finishes_in_bounded_subprocess(self):
        code = '''import sys
sys.path.insert(0, sys.argv[1])
import indexer
raw = '---\\ntitle: Existing\\ntags: [metadata]\\n---\\n' + '[' * 100000 + '\\n#bodytag'
result = indexer.parse_note_metadata(raw, 'brain/notes/n.md')
assert result[0] == 'Existing'
assert result[5] == ['bodytag', 'metadata']
assert result[-1] == []
'''
        result = subprocess.run([sys.executable, '-c', code, str(EXEC)], capture_output=True, text=True, timeout=3)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_existing_edges_and_closed_wiki_grammar_unchanged(self):
        raw = '---\ntitle: Existing\nlinks:\n  - target: brain/notes/explicit.md\n---\n' + '[' * 20000
        result = indexer.parse_note_metadata(raw, 'brain/notes/n.md')
        self.assertEqual(result[-1], [{'target': 'brain/notes/explicit.md'}])
        cases = {'[[target]]': ['target'], '[[target#anchor|label]]': ['target'],
                 '[[target|label]]': ['target'], '[[one]] and [[two]]': ['one', 'two'],
                 '[[incomplete': [], '[[bad] then [[good]]': ['good']}
        for body, expected in cases.items():
            with self.subTest(body=body):
                links = indexer.parse_note_metadata(body, 'brain/notes/n.md')[-1]
                self.assertEqual([link['target'] for link in links], expected)


if __name__ == '__main__':
    unittest.main()
