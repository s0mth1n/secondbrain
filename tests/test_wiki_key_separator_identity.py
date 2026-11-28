"""Only physical normalized LF lines delimit a wiki-key scalar."""
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import indexer
import store


class WikiKeySeparatorIdentityTests(unittest.TestCase):
    separators = ('\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029')

    def cli(self, root, *args):
        return subprocess.run([sys.executable, str(EXEC / 'indexer.py'), *args, str(root)],
                              capture_output=True, text=True, timeout=8)

    def edges(self, root):
        with sqlite3.connect(root / '.secondbrain/vault.fts5.db') as conn:
            return conn.execute('SELECT source_path,target_path,rel FROM edges ORDER BY 1,2,3').fetchall()

    def test_complete_key_read_and_real_graph_never_use_separator_prefix(self):
        for sep in self.separators:
            with self.subTest(separator=repr(sep)), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / 'brain').mkdir()
                key = 'alpha' + sep + 'omega'
                (root / 'brain/target.md').write_text('---\nwiki_key: ' + key + '\n---\nTarget')
                (root / 'brain/full.md').write_text('---\ntitle: Full\n---\n[[' + key + ']]')
                (root / 'brain/prefix.md').write_text('---\ntitle: Prefix\n---\n[[alpha]]')
                mapping = indexer.build_slug_map(tmp)
                self.assertEqual(mapping.get(key), 'brain/target.md')
                self.assertNotIn('alpha', mapping)
                self.assertEqual(store.read_note(tmp, key)['path'], 'brain/target.md')
                with self.assertRaises(FileNotFoundError):
                    store.read_note(tmp, 'alpha')
                result = self.cli(root, '--rebuild')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.edges(root), [('brain/full.md', 'brain/target.md', 'wikilink')])

    def test_complete_separator_key_collision_refuses_and_preserves_prior_index(self):
        for sep in self.separators:
            for route in ('--rebuild', '--upsert'):
                with self.subTest(separator=repr(sep), route=route), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    (root / 'brain').mkdir()
                    key = 'alpha' + sep + 'omega'
                    content = '---\nwiki_key: ' + key + '\n---\nBody'
                    (root / 'brain/one.md').write_text(content)
                    source = root / 'brain/source.md'
                    source.write_text('---\ntitle: Source\n---\n[[brain/one.md]]')
                    self.assertEqual(self.cli(root, '--rebuild').returncode, 0)
                    before = self.edges(root)
                    new = root / 'brain/two.md'
                    new.write_text(content)
                    source.write_text('---\ntitle: Source\n---\n[[' + key + ']]')
                    with self.assertRaisesRegex(ValueError, 'ambiguous note'):
                        store.read_note(tmp, key)
                    result = self.cli(root, route, *([str(new)] if route == '--upsert' else []))
                    self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
                    self.assertIn('Ambiguous link', result.stderr)
                    self.assertEqual(self.edges(root), before)


if __name__ == '__main__':
    unittest.main()
