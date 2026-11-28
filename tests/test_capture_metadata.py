"""Capture metadata must survive existing YAML and line parser contracts."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import yaml

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
def module(name, file):
    spec = importlib.util.spec_from_file_location(name, EXEC / file)
    result = importlib.util.module_from_spec(spec); spec.loader.exec_module(result); return result
store = module('metadata_store', 'store.py')
indexer = module('metadata_indexer', 'indexer.py')


class CaptureMetadataTests(unittest.TestCase):
    def test_safe_legacy_shapes_roundtrip_unchanged(self):
        shapes = [('Simple title', ['has space', 'project/x', 'foo:bar']), ("O'Brien", ['café', 'foo_bar', 'foo-bar']), ('Unicode café 日本', ['a.b', 'release@home']), ('Colon: hash # question?', ['foo"bar', "O'Brien"]), ('Path separator / and apostrophe inside', ['path\\home'])]
        for title, tags in shapes:
            with self.subTest(title=title), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                # Verify exact unchanged scaffold, YAML values, indexer title
                # and tags, canonical dedup identity and actual create result.
                store._validate_capture_metadata(title, ['note'] + tags)
                out = store.create_note(temp, 'note', 'shape', title=title, body='Body', tags=tags)
                raw = (root / out['path']).read_text()
                parsed = yaml.safe_load(raw.split('---', 2)[1])
                self.assertEqual(parsed['title'], title)
                self.assertEqual(parsed['tags'], ['note'] + tags)
                metadata = indexer.parse_note_metadata(raw, out['path'])
                self.assertEqual(metadata[0], title)
                self.assertEqual(metadata[5], sorted(['note'] + tags))
                self.assertTrue(store.dedup._fs_title_scan(temp, store.dedup.normalize_title(title)))
                expected = store._scaffold('Concept', title, 'shape', 'Body', ['note'] + tags, parsed['generated']['at'].strftime('%Y-%m-%d'), parsed['stale_after'].strftime('%Y-%m-%d'))
                self.assertEqual(raw, expected)

    def test_invalid_shapes_refuse_before_any_store_side_effect(self):
        cases = [(123, []), (None, []), ('Good', 'string-not-list'), ('Good', [True]), ('Good', [None]), ('Bad\ntruth_state: superseded', []), ('Bad\rtitle', []), ('Bad\x00title', []), ('Bad\u2028title', []), ('Release "Phoenix"', []), ('Windows C:\\Tools', []), ("Ends apostrophe'", []), ('Good', ['x\ntruth_state: superseded']), ('Good', ['a # comment']), ('Good', ['x: y']), ('Good', ['[array]']), ('Good', ['true']), ('Good', ['123']), ('Good', ['"quoted"']), ('Good', ['-dash']), ('Good', ['  spaced']), ('Good', ['']), ('Good', ['*alias']), ('Good', ['null'])]
        for title, tags in cases:
            with self.subTest(title=title, tags=tags), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                with mock.patch.object(store, '_ensure_index') as index, mock.patch.object(store, 'write_lock') as lock:
                    with self.assertRaises(ValueError): store.create_note(temp, 'note', 'unsafe', title=title, body='Body', tags=tags)
                    self.assertFalse(index.called); self.assertFalse(lock.called)
                self.assertEqual(list(root.iterdir()), [])

    def test_cli_metadata_error_has_no_files(self):
        with tempfile.TemporaryDirectory() as temp:
            cmd = [sys.executable, str(EXEC / 'store.py'), '--vault', temp, 'capture', 'note', 'unsafe', '--title', 'Bad\ntruth_state: superseded', '--body', 'Body']
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn('error', json.loads(result.stdout))
            self.assertEqual(list(Path(temp).iterdir()), [])


if __name__ == '__main__': unittest.main()
