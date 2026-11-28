"""Alias discovery normalizes newlines without changing byte revisions."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import store


class ReadAliasNewlineTests(unittest.TestCase):
    def test_title_and_wiki_key_resolve_for_supported_newline_styles(self):
        for eol in (b'\n', b'\r\n', b'\r'):
            with self.subTest(eol=eol), tempfile.TemporaryDirectory() as tmp:
                raw = eol.join([b'---', b'title: Shared Alias', b'wiki_key: shared-key', b'---', b'Body', b''])
                (Path(tmp) / 'note.md').write_bytes(raw)
                exact = store.read_note(tmp, 'note.md')
                for alias in ('Shared Alias', 'shared-key'):
                    self.assertEqual(store.read_note(tmp, alias), exact)
                self.assertEqual(exact['content'], raw.decode().replace('\r\n', '\n').replace('\r', '\n'))
                self.assertEqual(exact['revision'], hashlib.sha256(raw).hexdigest()[:16])

    def test_crlf_or_cr_competing_alias_is_not_silently_ignored(self):
        for eol in (b'\r\n', b'\r'):
            with self.subTest(eol=eol), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / 'first.md').write_text('---\ntitle: Shared Alias\nwiki_key: shared-key\n---\nFirst')
                (Path(tmp) / 'second.md').write_bytes(eol.join([
                    b'---', b'title: Shared Alias', b'wiki_key: shared-key', b'---', b'Second']))
                for alias in ('Shared Alias', 'shared-key'):
                    with self.assertRaisesRegex(ValueError, 'ambiguous note'):
                        store.read_note(tmp, alias)
                self.assertEqual(store.read_note(tmp, 'first.md')['path'], 'first.md')

    def test_unclosed_and_body_headers_remain_ineligible(self):
        for eol in (b'\n', b'\r\n', b'\r'):
            for lines in ([b'---', b'title: Unclosed Alias', b'Body'],
                          [b'# Body', b'title: Unclosed Alias', b'---', b'Tail']):
                with self.subTest(eol=eol, lines=lines), tempfile.TemporaryDirectory() as tmp:
                    (Path(tmp) / 'note.md').write_bytes(eol.join(lines))
                    with self.assertRaises(FileNotFoundError):
                        store.read_note(tmp, 'Unclosed Alias')


if __name__ == '__main__':
    unittest.main()
