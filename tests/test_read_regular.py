"""memory_read special sources return prompt errors, never block the server."""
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

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import store


class ReadRegularTests(unittest.TestCase):
    def test_api_fifo_exact_stem_and_unrelated_alias_return_promptly(self):
        driver = 'import sys;sys.path.insert(0,sys.argv[1]);import store;\ntry: store.read_note(sys.argv[2],sys.argv[3])\nexcept ValueError as e: print(e);sys.exit(3)'
        for query in ['brain/pipe.md', 'pipe', 'Good Alias']:
            with self.subTest(query=query), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); (root / 'brain').mkdir(); os.mkfifo(root / 'brain/pipe.md')
                (root / 'brain/good.md').write_text('---\ntitle: Good Alias\n---\nBody')
                p = subprocess.run([sys.executable, '-c', driver, str(EXEC), temp, query], capture_output=True, text=True, timeout=3)
                self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
                self.assertIn('not a regular file', p.stdout)
                self.assertIn('pipe.md', p.stdout)

    def test_mcp_returns_tool_error_then_keeps_serving(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); (root / 'brain').mkdir(); os.mkfifo(root / 'brain/pipe.md')
            raw = b'# Good\r\nBody\r'; (root / 'brain/good.md').write_bytes(raw)
            requests = [
                {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2024-11-05', 'capabilities': {}, 'clientInfo': {'name': 'test', 'version': '1'}}},
                {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'memory_read', 'arguments': {'path': 'brain/pipe.md'}}},
                {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'memory_read', 'arguments': {'path': 'brain/good.md'}}},
            ]
            p = subprocess.run([sys.executable, str(EXEC / 'mcp_server.py')], input='\n'.join(json.dumps(x) for x in requests) + '\n', env=dict(os.environ, SECOND_BRAIN_DIR=temp), capture_output=True, text=True, timeout=4)
            self.assertEqual(p.returncode, 0, p.stderr)
            rows = {x['id']: x for x in map(json.loads, p.stdout.splitlines()) if 'id' in x}
            self.assertTrue(rows[2]['result']['isError'])
            self.assertIn('not a regular file', rows[2]['result']['content'][0]['text'])
            good = json.loads(rows[3]['result']['content'][0]['text'])
            self.assertEqual(good['revision'], hashlib.sha256(raw).hexdigest()[:16])
            self.assertEqual(good['content'], '# Good\nBody\n')

    def test_unreadable_lookup_refuses_instead_of_partial_match(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); (root / 'good.md').write_text('---\ntitle: Alias\n---\nBody')
            blocked = root / 'blocked.md'; blocked.write_text('---\ntitle: Alias\n---\nBody'); blocked.chmod(0)
            try:
                with self.assertRaises(store.ReadUnverifiedError): store.read_note(temp, 'Alias')
            finally: blocked.chmod(0o600)

    def test_containment_inside_symlink_and_outside_refusal(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as other:
            root = Path(temp); note = root / 'good.md'; note.write_text('Good')
            (root / 'inside.md').symlink_to(note)
            self.assertEqual(store.read_note(temp, 'inside.md')['content'], 'Good')
            outside = Path(other) / 'outside.md'; outside.write_text('Private'); (root / 'outside.md').symlink_to(outside)
            with self.assertRaises(ValueError): store.read_note(temp, 'outside.md')

    def test_ineligible_symlinks_do_not_block_stem_or_alias_but_collisions_still_do(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as other:
            root = Path(temp); (root / 'good.md').write_text('---\ntitle: Good Alias\n---\nBody')
            (root / 'broken.md').symlink_to(root / 'missing.md')
            (root / 'loop.md').symlink_to(root / 'loop.md')
            outside = Path(other) / 'private.md'; outside.write_text('---\ntitle: good\n---\nPrivate')
            (root / 'outside.md').symlink_to(outside)
            for query in ['good', 'Good Alias']:
                self.assertEqual(store.read_note(temp, query)['path'], 'good.md')
            for query in ['broken.md', 'loop.md', 'outside.md']:
                with self.assertRaises(ValueError): store.read_note(temp, query)
            (root / 'competing.md').write_text('---\nwiki_key: good\n---\nBody')
            with self.assertRaisesRegex(ValueError, 'ambiguous note'): store.read_note(temp, 'good')
            (root / 'competing.md').chmod(0)
            try:
                with self.assertRaises(store.ReadUnverifiedError): store.read_note(temp, 'good')
            finally: (root / 'competing.md').chmod(0o600)

    def test_descriptor_metadata_change_refuses_and_os_errors_pathful(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); note = root / 'good.md'; note.write_text('Good')
            original = store.os.fstat; calls = 0
            def changed(fd):
                nonlocal calls
                result = original(fd); calls += 1
                if calls == 2:
                    note.write_text('Changed content')
                    result = original(fd)
                return result
            with mock.patch.object(store.os, 'fstat', side_effect=changed):
                with self.assertRaises(store.ReadUnverifiedError): store.read_note(temp, 'good.md')
            with mock.patch.object(store.os, 'open', side_effect=PermissionError('denied')):
                with self.assertRaisesRegex(store.ReadUnverifiedError, 'good.md'): store.read_note(temp, 'good.md')


if __name__ == '__main__': unittest.main()
