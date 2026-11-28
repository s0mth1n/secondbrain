"""Only physical LF boundaries introduce tags in index and startup parsers."""
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import indexer


def load_context(root):
    spec = importlib.util.spec_from_file_location('physical_tag_context', EXEC / 'context.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.VAULT_DIR = root
    module.BRAIN_DIR = str(root / 'brain')
    module.DB_PATH = str(root / '.secondbrain/vault.fts5.db')
    return module


class TagPhysicalLineTests(unittest.TestCase):
    def test_title_cannot_create_tag_field_and_scalar_tag_stays_whole(self):
        context = load_context(Path('/nonexistent'))
        for sep in ('\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029'):
            with self.subTest(separator=repr(sep)):
                for parser in (indexer.parse_tags, context._startup_tags):
                    self.assertEqual(parser('title: ordinary' + sep + 'tags: [aster]'), [])
                    self.assertEqual(parser('tags: ordinary' + sep + 'other'), ['ordinary' + sep + 'other'])
                    self.assertEqual(parser('tags:\n  - ordinary' + sep + 'other'), ['ordinary' + sep + 'other'])
                    self.assertEqual(parser('title: ordinary' + sep + 'tail\ntags: [aster] # comment'), ['aster'])

    def test_actual_rebuild_and_startup_exclude_phantom_tags(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            notes = root / 'brain/notes'
            notes.mkdir(parents=True)
            (notes / 'phantom.md').write_text('---\ntitle: ordinary\u2028tags: [aster]\n---\nBody')
            (notes / 'real.md').write_text('---\ntitle: Real\ntags:\n  - aster # comment\n---\nBody')
            context = load_context(root)
            def active():
                rows, old = context.get_scoped_knowledge('aster', max_items=20)
                self.assertEqual(old, [])
                return {Path(row['file']).stem for row in rows}
            self.assertEqual(active(), {'real'})
            subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp], check=True, capture_output=True)
            with sqlite3.connect(context.DB_PATH) as conn:
                self.assertEqual(conn.execute("SELECT tags FROM vault WHERE path='brain/notes/phantom.md'").fetchone()[0], '')
            # Indexed startup deliberately matches title substrings too; the
            # full literal title still contains aster, so inclusion is valid.
            self.assertEqual(active(), {'real', 'phantom'})
            result = subprocess.run(['bash', str(EXEC / 'search-fts.sh'), '--query', 'Body', '--tag', 'aster', '--format', 'json'], env=dict(os.environ, SECOND_BRAIN_DIR=tmp), capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual({Path(row['path']).stem for row in json.loads(result.stdout)}, {'real'})
            content = (notes / 'phantom.md').read_text()
            self.assertIsNotNone(context._changed_startup_note(content, 'brain/notes/phantom.md', ('aster', 'aster')))


if __name__ == '__main__':
    unittest.main()
