"""Strict boundaries and lossless byte handling for metadata rewrites."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location(
    'boundary_frontmatter', Path(__file__).resolve().parents[1] / 'execution/frontmatter.py')
fm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fm)


class FrontmatterBoundaries(unittest.TestCase):
    def test_empty_and_nonempty_blocks_roundtrip(self):
        for lines in ([], [''], ['', ''], ['title: A'], ['title: A', ''],
                      ['generated:', '  at: 2026-11-25'], ['# only a comment']):
            for tail in ('---', '---\n', '---\n\nBody\r\n',
                         '---\n  indented body\n\n', '---\n---\nBody'):
                with self.subTest(lines=lines, tail=tail):
                    raw = '---\n' + ('\n'.join(lines) + '\n' if lines else '') + tail
                    self.assertEqual(fm.split(raw), (lines, tail))
                    self.assertEqual(fm.join(*fm.split(raw)), raw)
                    fm.verify_roundtrip(raw)
                    self.assertTrue(fm.has_frontmatter(raw))

    def test_prefixes_are_not_fences(self):
        for raw in ('---extra\ntitle: A\n---\nBody', '----\ntitle: A\n---',
                    '---', '---\ntitle: A', ' ---\ntitle: A\n---',
                    '---\ntitle: A\n---oops\nBody',
                    '---\ntitle: A\n----\nBody',
                    '---\ntitle: A\n--- # comment\nBody'):
            with self.subTest(raw=raw):
                self.assertIsNone(fm.split(raw))
                self.assertFalse(fm.has_frontmatter(raw))
                with self.assertRaises(ValueError):
                    fm.verify_roundtrip(raw)

    def test_false_closing_prefix_kept_in_metadata(self):
        raw = '---\nscalar: |\n  text\n---not-a-fence\nother: A\n---\nBody'
        lines, tail = fm.split(raw)
        self.assertIn('---not-a-fence', lines)
        self.assertEqual(tail, '---\nBody')
        self.assertEqual(fm.join(lines, tail), raw)

    def test_crlf_metadata_refused_without_conversion(self):
        for raw in (b'---\r\ntitle: A\r\n---\r\nBody\r\n',
                    b'---\ntitle: A\r\n---\nBody',
                    b'---\ntitle: A\n---\r\nBody'):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'note.md'
                path.write_bytes(raw)
                self.assertIsNone(fm.read(path))
                self.assertEqual(path.read_bytes(), raw)

    def test_read_preserves_body_newlines(self):
        raw = b'---\ntitle: A\n---\nBody\r\nTrailing\r\n\r\n'
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'note.md'
            path.write_bytes(raw)
            self.assertEqual(fm.join(*fm.read(path)).encode(), raw)


if __name__ == '__main__':
    unittest.main()
