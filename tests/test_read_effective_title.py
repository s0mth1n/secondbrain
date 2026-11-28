"""Read-title identity follows the existing indexer and dedup line contract."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import store
spec = importlib.util.spec_from_file_location('read_title_indexer', EXEC / 'indexer.py')
indexer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(indexer)


class ReadEffectiveTitleTests(unittest.TestCase):
    def test_inner_quotes_and_last_top_level_title_match_indexed_identity(self):
        fixtures = [
            ('title: "O\'Brien"', "O'Brien", 'O'),
            ('title: Release "Phoenix"', 'Release "Phoenix', 'Release'),
            ('title: Earlier\ntitle: Final title', 'Final title', 'Earlier'),
            ('title: Outer\n  title: Nested', 'Outer', 'Nested'),
        ]
        for fm, expected, not_alias in fixtures:
            with self.subTest(fm=fm), tempfile.TemporaryDirectory() as tmp:
                raw = '---\n' + fm + '\nwiki_key: existing-key\n---\nBody'
                note = Path(tmp) / 'note.md'
                note.write_text(raw)
                indexed = indexer.parse_note_metadata(raw, 'note.md')[0]
                self.assertEqual(indexed, expected)
                self.assertEqual(store.read_note(tmp, indexed)['path'], 'note.md')
                self.assertEqual(store.read_note(tmp, 'existing-key')['path'], 'note.md')
                with self.assertRaises(FileNotFoundError):
                    store.read_note(tmp, not_alias)

    def test_inner_apostrophe_competing_title_cannot_hide_ambiguity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('one.md', 'two.md'):
                (root / name).write_text('---\ntitle: "O\'Brien"\n---\nBody')
            with self.assertRaisesRegex(ValueError, 'ambiguous note'):
                store.read_note(tmp, "O'Brien")
            self.assertEqual(store.read_note(tmp, 'one.md')['path'], 'one.md')


if __name__ == '__main__':
    unittest.main()
