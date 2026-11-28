"""Wiki-key read aliases retain complete scalar lines, never prefixes/spillover."""
from pathlib import Path
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import store


class ReadFullWikiKeyTests(unittest.TestCase):
    def test_inner_quotes_resolve_full_key_not_truncated_prefix(self):
        for scalar, key, prefix in [("O'Brien", "O'Brien", 'O'),
                                    ('\'O\'Brien\'', "O'Brien", 'O'),
                                    ('release "Phoenix" key', 'release "Phoenix" key', 'release')]:
            with self.subTest(scalar=scalar), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / 'note.md').write_text('---\nwiki_key: ' + scalar + '\n---\nBody')
                self.assertEqual(store.read_note(tmp, key)['path'], 'note.md')
                with self.assertRaises(FileNotFoundError):
                    store.read_note(tmp, prefix)

    def test_blank_key_never_borrows_following_line_or_later_duplicate(self):
        for suffix in ('title: Neutral', 'wiki_key: later', '  nested: value'):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / 'note.md').write_text('---\nwiki_key: \n' + suffix + '\n---\nBody')
                for alias in (suffix, 'later'):
                    with self.assertRaises(FileNotFoundError):
                        store.read_note(tmp, alias)

    def test_first_key_precedence_and_competing_full_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'one.md').write_text('---\nwiki_key: "O\'Brien"\nwiki_key: later\n---\nBody')
            self.assertEqual(store.read_note(tmp, "O'Brien")['path'], 'one.md')
            with self.assertRaises(FileNotFoundError):
                store.read_note(tmp, 'later')
            (root / 'two.md').write_text('---\nwiki_key: O\'Brien\n---\nBody')
            with self.assertRaisesRegex(ValueError, 'ambiguous note'):
                store.read_note(tmp, "O'Brien")
            self.assertEqual(store.read_note(tmp, 'one.md')['path'], 'one.md')


if __name__ == '__main__':
    unittest.main()
