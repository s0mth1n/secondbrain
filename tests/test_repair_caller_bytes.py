"""Actual rewrite fixtures, never run against the repository's notes."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
SHAPES = {
    'fix-yaml-frontmatter.py': b'links:   - target: brain/notes/target.md\n    rel: related_to\n[]\ntitle: Sample\n',
    'fix-edge-targets.py': b'title: Sample\nlinks:\n  - target: target\n    rel: related_to\n',
}


class RepairCallerBytes(unittest.TestCase):
    def run_tool(self, root, script, *args):
        return subprocess.run([sys.executable, str(EXEC / script), '--vault', str(root), *args],
                              env={**os.environ, 'SECOND_BRAIN_DIR': str(root)},
                              text=True, capture_output=True, check=False)

    def fixture(self, root, script, body):
        notes = root / 'brain/notes'
        notes.mkdir(parents=True)
        (notes / 'target.md').write_bytes(b'---\ntitle: Target\n---\nTarget\n')
        sample = notes / 'sample.md'
        sample.write_bytes(b'---\n' + SHAPES[script] + b'---\n' + body)
        return sample

    def test_actual_apply_preserves_body_bytes_and_is_idempotent(self):
        for script in SHAPES:
            for body in (b'Body\r\nkeep\r\n\r\n', b'\n  indented\n\n',
                         b'Body\rkeep\n', b'no final newline', b'',
                         'café\n'.encode()):
                with self.subTest(script=script, body=body), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    sample = self.fixture(root, script, body)
                    original = sample.read_bytes()
                    dry = self.run_tool(root, script)
                    self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
                    self.assertEqual(sample.read_bytes(), original)
                    result = self.run_tool(root, script, '--apply')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    changed = sample.read_bytes()
                    self.assertNotEqual(changed, original)
                    self.assertEqual(changed.split(b'\n---\n', 1)[1], body)
                    again = self.run_tool(root, script, '--apply')
                    self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
                    self.assertEqual(sample.read_bytes(), changed)

    def test_unsupported_framing_visible_and_blocks_all_writes(self):
        for script in SHAPES:
            for malformed in (b'---\r\ntitle: Odd\r\n---\r\nBody\r\n',
                              b'---\ntitle: Odd\n---extra\nBody\n',
                              b'---\ntitle: Odd\n', b'---extra\ntitle: Odd\n---\n'):
                for mode in ([], ['--check'], ['--apply']):
                    with self.subTest(script=script, malformed=malformed, mode=mode), tempfile.TemporaryDirectory() as tmp:
                        root = Path(tmp)
                        sample = self.fixture(root, script, b'Body\r\n')
                        other = sample.with_name('unsupported.md')
                        other.write_bytes(malformed)
                        before = {p: p.read_bytes() for p in root.rglob('*.md')}
                        result = self.run_tool(root, script, *mode)
                        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                        self.assertIn('[SKIP]', result.stderr)
                        self.assertIn('unsupported.md', result.stderr)
                        self.assertIn('no files written', result.stderr)
                        self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_bom_and_invalid_utf8_report_path_without_traceback(self):
        for script in SHAPES:
            for raw in (b'\xef\xbb\xbf---\ntitle: BOM\n---\nBody',
                        b'---\ntitle: \xff\n---\nBody', b'# Plain\n\xff'):
                for mode in ([], ['--check'], ['--apply']):
                    with self.subTest(script=script, raw=raw, mode=mode), tempfile.TemporaryDirectory() as tmp:
                        root = Path(tmp)
                        sample = self.fixture(root, script, b'Body\r\n')
                        bad = sample.with_name('bad.md')
                        bad.write_bytes(raw)
                        before = {p: p.read_bytes() for p in root.rglob('*.md')}
                        result = self.run_tool(root, script, *mode)
                        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                        self.assertIn('bad.md', result.stderr)
                        self.assertNotIn('Traceback', result.stderr)
                        self.assertIn('[SKIP]', result.stderr)
                        self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_unambiguous_horizontal_rules_do_not_block_other_repairs(self):
        for script in SHAPES:
            for prefix in (b'----\n', b'-----  \n', b'----\r\n'):
                with self.subTest(script=script, prefix=prefix), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    sample = self.fixture(root, script, b'Body\r\n')
                    plain = sample.with_name('plain.md')
                    raw = prefix + b'# Plain Markdown\nBody\r\n'
                    plain.write_bytes(raw)
                    before = sample.read_bytes()
                    result = self.run_tool(root, script, '--apply')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertNotEqual(sample.read_bytes(), before)
                    self.assertEqual(plain.read_bytes(), raw)

    def test_plain_markdown_without_frontmatter_remains_optional(self):
        for script in SHAPES:
            with self.subTest(script=script), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                notes = root / 'brain/notes'
                notes.mkdir(parents=True)
                path = notes / 'plain.md'
                path.write_bytes(b'# Plain\nBody\r\n')
                result = self.run_tool(root, script, '--check')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(path.read_bytes(), b'# Plain\nBody\r\n')


if __name__ == '__main__':
    unittest.main()
