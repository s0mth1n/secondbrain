"""Actual migration preserves body bytes and refuses unsupported whole batches."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution/migrate-edges.py'


class MigrationSafety(unittest.TestCase):
    def run_tool(self, root, *mode):
        return subprocess.run([sys.executable, str(EXEC), '--vault', str(root), *mode], capture_output=True, text=True, timeout=3)

    def fixture(self, root, body=b'Body\r\nkeep\r\n', metadata=None):
        notes = root / 'brain/notes'
        notes.mkdir(parents=True, exist_ok=True)
        note = notes / 'a.md'
        if metadata is None:
            metadata = b'title: Sample\ngenerated:\n  at: 2026-11-25\nlinks:\n  - target: target\n    rel: related_to\n'
        note.write_bytes(b'---\n' + metadata + b'---\n' + body)
        return note

    def test_body_bytes_and_idempotency(self):
        for body in (b'Body\r\nkeep\r\n', b'\n  indent\rtext\n\n', b'', b'no newline', 'café\n'.encode()):
            with self.subTest(body=body), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); note = self.fixture(root, body)
                original = note.read_bytes()
                self.assertEqual(self.run_tool(root).returncode, 0)
                self.assertEqual(note.read_bytes(), original)
                result = self.run_tool(root, '--apply')
                self.assertEqual(result.returncode, 0, result.stderr)
                changed = note.read_bytes()
                self.assertNotEqual(changed, original)
                self.assertEqual(changed.split(b'\n---\n', 1)[1], body)
                self.assertIn(b'valid_from: "2026-11-25"', changed)
                result = self.run_tool(root, '--apply', '--check')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(note.read_bytes(), changed)

    def test_unsupported_shapes_block_safe_sibling_before_write(self):
        shapes = (b'---\r\nlinks: []\r\n---\r\nBody', b'---\ntitle: \xff\n---\n',
                  b'---\nlinks:\n  - target: x\n    unknown: keep\n---\nBody',
                  b'---\nlinks:\n  - target: x\n    target: y\n---\n',
                  b'---\nlinks:\n  - target: x # comment\n---\n',
                  b'---\nlinks: [{target: x}]\n---\n',
                  b'---\nlinks: &edges\n  - target: x\n---\n',
                  b'---\nlinks:\n  - target: true\n---\n',
                  b'---\nlinks:\n  - target: x\n    source: old\n    source_id: new\n---\n',
                  b'---\nlinks:\n  - target: x\n    confidence: .nan\n---\n',
                  b'---\nlinks:\n  - target: x\n    confidence: false\n---\n',
                  b'---\nlinks:\n  - target: x\n    rel: [related_to]\n---\n')
        for raw in shapes:
            for mode in ([], ['--check'], ['--apply']):
                with self.subTest(raw=raw, mode=mode), tempfile.TemporaryDirectory() as temp:
                    root = Path(temp); note = self.fixture(root); original = note.read_bytes()
                    bad = note.with_name('z.md'); bad.write_bytes(raw)
                    result = self.run_tool(root, *mode)
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertIn('z.md', result.stderr)
                    self.assertIn('no files written', result.stderr)
                    self.assertNotIn('Traceback', result.stderr)
                    self.assertEqual(note.read_bytes(), original)
                    self.assertEqual(bad.read_bytes(), raw)

    def test_quoted_scalars_legacy_alias_and_wikilink(self):
        import yaml
        target = 'note: a "quote" and \\ slash'
        metadata = ('title: Preserve\nlinks:\n  - target: ' + json.dumps(target) + '\n    predicate: custom_relation\n    source: "origin: report"\n  - "[[legacy]]"\nnext: untouched\n').encode()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); note = self.fixture(root, metadata=metadata)
            result = self.run_tool(root, '--apply')
            self.assertEqual(result.returncode, 0, result.stderr)
            data = yaml.safe_load(note.read_text().split('---', 2)[1])
            self.assertEqual(data['links'][0]['target'], target)
            self.assertEqual(data['links'][0]['source_id'], 'origin: report')
            self.assertEqual(data['links'][0]['rel'], 'custom_relation')
            self.assertEqual(data['links'][0]['confidence'], 0.9)
            self.assertEqual(data['links'][1]['target'], 'legacy')
            self.assertEqual(data['links'][1]['confidence'], 0.5)
            self.assertEqual(data['next'], 'untouched')

    def test_special_sources_refuse_bounded(self):
        import os
        for shape in ('fifo', 'symlink', 'directory'):
            with self.subTest(shape=shape), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); note = self.fixture(root); original = note.read_bytes()
                bad = note.with_name('z.md')
                if shape == 'fifo': os.mkfifo(bad)
                elif shape == 'symlink': bad.symlink_to(note)
                else: bad.mkdir()
                result = self.run_tool(root, '--apply')
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn('z.md', result.stderr)
                self.assertEqual(note.read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
