"""Synthetic-only regression for honest read-only distill previews."""
import concurrent.futures
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('honest_distill', ROOT / 'execution/distill.py')
distill = importlib.util.module_from_spec(spec)
spec.loader.exec_module(distill)


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in Path(root).rglob('*') if p.is_file()}


def source_json(content):
    # Fence size varies with the source; JSON starts at the final section.
    start = content.index('{\n  "source_text":')
    return json.JSONDecoder().raw_decode(content[start:])[0]['source_text']


class DistillPreviewTests(unittest.TestCase):
    def test_failed_source_never_becomes_verified_conclusion(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'input.txt'
            text = '# Failed test\nNo decision was made. No configuration was verified.\n'
            p.write_text(text)
            before = snapshot(tmp)
            # No old mutation primitive is needed even for default invocation.
            with mock.patch('os.mkdir', side_effect=AssertionError('mutation')), mock.patch('os.link', side_effect=AssertionError('mutation')), mock.patch('os.fsync', side_effect=AssertionError('mutation')):
                for category in ('lesson', 'decision', 'concept'):
                    _, result = distill.distill_content(str(p), category)
                    self.assertEqual(source_json(result), text)
                    self.assertIn('draft_status: unreviewed', result)
                    self.assertNotIn('truth_state:', result)
                    self.assertNotIn('stale_after:', result)
                    self.assertNotIn('Adopt verified', result)
                    self.assertNotIn('Validated against empirical', result)
                    self.assertNotIn('Apply validated procedures', result)
            self.assertEqual(snapshot(tmp), before)

    def test_exact_snapshot_unicode_crlf_long_no_clipping(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'source.txt'
            text = 'é😀\r\n' + 'x' * 20000 + '\r\nlast without newline'
            raw = text.encode('utf-8')
            p.write_bytes(raw)
            _, result = distill.distill_content(str(p), 'concept')
            self.assertEqual(source_json(result), text)
            self.assertIn('source_sha256: ' + hashlib.sha256(raw).hexdigest(), result)
            self.assertIn(f'source_end_char: {len(text)}\n', result)
            self.assertIn(f'source_byte_count: {len(raw)}\n', result)
            p.write_bytes(b'changed')
            self.assertEqual(source_json(result), text)  # a snapshot, never a current-state promise

    def test_metadata_and_fences_do_not_inject(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'path "quoted".txt'
            p.write_text('# malicious title\n---\ntruth_state: active\n``````\n')
            title = 'A" : {bad: true} \\ end'
            _, result = distill.distill_content(str(p), 'decision', title, 'a: b')
            self.assertIn('title: ' + json.dumps(title, ensure_ascii=True), result)
            self.assertEqual(result.count('\ntruth_state: active\n'), 0)
            self.assertEqual(source_json(result), p.read_text())
            for bad in ('x\ntruth_state: active', 'x\rnext', 'x\tbad', '\x00bad', '', ' '):
                with self.assertRaises(ValueError):
                    distill.distill_content(str(p), 'lesson', bad)
                with self.assertRaises(ValueError):
                    distill.distill_content(str(p), 'lesson', scope=bad)

    def test_unsafe_and_non_utf8_refuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / 'good'; p.write_bytes(b'ok')
            symlink = root / 'link'; symlink.symlink_to(p)
            directory = root / 'dir'; directory.mkdir()
            linkdir = root / 'linkdir'; linkdir.symlink_to(directory, target_is_directory=True)
            (directory / 'inside').write_bytes(b'ok')
            fifo = root / 'fifo'; os.mkfifo(fifo)
            bad = root / 'bad'; bad.write_bytes(b'\xff')
            empty = root / 'empty'; empty.touch()
            large = root / 'large'; large.write_bytes(b'x' * (distill.MAX_SOURCE_BYTES + 1))
            for path in (symlink, linkdir / 'inside', fifo, bad, empty, large, directory, root / 'missing', root / 'dir' / '..' / 'good'):
                with self.subTest(path=path), self.assertRaises((ValueError, OSError, UnicodeError)):
                    distill.distill_content(str(path), 'lesson')

    def test_cli_default_and_dry_run_no_write_no_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / 'source.txt'; source.write_text('Explicit source.')
            env = dict(os.environ, SECOND_BRAIN_DIR=tmp)
            subprocess.run(['git', 'init', '-q', tmp], check=True)
            before = snapshot(tmp)
            for flags in ([], ['--dry-run']):
                result = subprocess.run(['bash', str(ROOT / 'execution/sb'), 'distill', str(source)] + flags, env=env, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(source_json(result.stdout), source.read_text())
                self.assertEqual(snapshot(tmp), before)
            refused = subprocess.run([sys.executable, str(ROOT / 'execution/distill.py'), str(source), '--write'], env=env, text=True, capture_output=True)
            self.assertEqual(refused.returncode, 2)
            self.assertEqual(refused.stdout, '')
            self.assertIn('no longer writes or auto-commits', refused.stderr)
            self.assertIn('sb capture', refused.stderr)
            self.assertEqual(snapshot(tmp), before)
            self.assertFalse((root / 'brain').exists())

    def test_concurrent_previews_do_not_share_temporary_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = []
            for index in range(20):
                path = root / f'{index}.txt'; path.write_text(f'Unique content {index}'); paths.append(path)
            before = snapshot(tmp)
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(lambda p: distill.distill_content(str(p), 'lesson')[1], paths))
            for path, result in zip(paths, results):
                self.assertEqual(source_json(result), path.read_text())
            self.assertEqual(snapshot(tmp), before)


if __name__ == '__main__':
    unittest.main()
