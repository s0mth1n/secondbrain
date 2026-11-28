"""Read-only lookup compatibility must never broaden writable framing."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'execution/fix-edge-targets.py'


class LookupCompatibility(unittest.TestCase):
    def test_lookup_bom_crlf_supported_without_touching_lookup_bytes(self):
        for bom in (b'', b'\xef\xbb\xbf'):
            for newline in (b'\n', b'\r\n'):
                for has_alias in (False, True):
                    with self.subTest(bom=bom, newline=newline, has_alias=has_alias), tempfile.TemporaryDirectory() as tmp:
                        root = Path(tmp)
                        notes = root / 'brain/notes'
                        notes.mkdir(parents=True)
                        docs = root / 'docs'
                        docs.mkdir()
                        metadata = b'wiki_key: desired' if has_alias else b'title: Reference'
                        lookup = docs / 'reference.md'
                        raw = bom + newline.join((b'---', metadata, b'---', b'Body', b''))
                        lookup.write_bytes(raw)
                        target = 'desired' if has_alias else 'reference'
                        source = notes / 'source.md'
                        source.write_bytes(('---\nlinks:\n  - target: ' + target + '\n---\nBody\r\n').encode())
                        result = subprocess.run([sys.executable, str(SCRIPT), '--vault', tmp, '--apply', '--check'], capture_output=True, text=True)
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertIn(b'docs/reference.md', source.read_bytes())
                        self.assertEqual(lookup.read_bytes(), raw)

    def test_same_formats_in_brain_remain_refused_for_repair(self):
        for raw in (b'---\r\ntitle: Source\r\n---\r\nBody',
                    b'\xef\xbb\xbf---\ntitle: Source\n---\nBody'):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                notes = root / 'brain/notes'
                notes.mkdir(parents=True)
                source = notes / 'source.md'
                source.write_bytes(raw)
                result = subprocess.run([sys.executable, str(SCRIPT), '--vault', tmp, '--apply'], capture_output=True, text=True)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual(source.read_bytes(), raw)
                self.assertIn('source.md', result.stderr)
                self.assertNotIn('Traceback', result.stderr)


if __name__ == '__main__':
    unittest.main()
