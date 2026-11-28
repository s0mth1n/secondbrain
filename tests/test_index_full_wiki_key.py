"""Full wiki-key aliases drive edges and refresh collision checks."""
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import indexer


class IndexFullWikiKeyTests(unittest.TestCase):
    def note(self, root, name, key=None, body='Body'):
        p = root / 'brain' / name
        p.parent.mkdir(exist_ok=True)
        p.write_text('---\ntitle: Neutral\n' + (('wiki_key: ' + key + '\n') if key is not None else '') + '---\n' + body)
        return p

    def cli(self, root, *args):
        return subprocess.run([sys.executable, str(EXEC / 'indexer.py'), *args, str(root)],
                              capture_output=True, text=True, timeout=8)

    def rows(self, root):
        with sqlite3.connect(root / '.secondbrain/vault.fts5.db') as c:
            return (c.execute('SELECT path,content FROM vault ORDER BY path').fetchall(),
                    c.execute('SELECT source_path,target_path,rel FROM edges ORDER BY 1,2,3').fetchall())

    def test_full_key_builds_edge_and_prefix_does_not(self):
        for scalar, key, prefix in [("O'Brien", "O'Brien", 'O'),
                                    ('"release \'Phoenix\' key"', "release 'Phoenix' key", 'release')]:
            with self.subTest(scalar=scalar), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self.note(root, 'target.md', scalar)
                self.note(root, 'source.md', body='[[' + key + ']]')
                mapping = indexer.build_slug_map(tmp)
                self.assertEqual(mapping.get(key), 'brain/target.md')
                self.assertNotIn(prefix, mapping)
                self.assertEqual(self.cli(root, '--rebuild').returncode, 0)
                self.assertEqual(self.rows(root)[1], [('brain/source.md', 'brain/target.md', 'wikilink')])
                self.note(root, 'source.md', body='[[' + prefix + ']]')
                self.assertEqual(self.cli(root, '--rebuild').returncode, 0)
                self.assertEqual(self.rows(root)[1], [])

    def test_full_key_collision_refuses_rebuild_and_upsert_preserves_prior_index(self):
        for route in ('--rebuild', '--upsert'):
            with self.subTest(route=route), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self.note(root, 'one.md', "O'Brien")
                source = self.note(root, 'source.md', body='[[brain/one.md]]')
                self.assertEqual(self.cli(root, '--rebuild').returncode, 0)
                prior = self.rows(root)
                new = self.note(root, 'two.md', '"O\'Brien"')
                source.write_text(source.read_text().replace('[[brain/one.md]]', "[[O'Brien]]"))
                result = self.cli(root, route, *([str(new)] if route == '--upsert' else []))
                self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
                self.assertIn('Ambiguous link', result.stderr)
                self.assertEqual(self.rows(root), prior)

    def test_key_retarget_refreshes_unchanged_source_and_blank_first_key_stays_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = self.note(root, 'old.md', "O'Brien")
            new = self.note(root, 'new.md')
            source = self.note(root, 'source.md', body="[[O'Brien]]")
            self.assertEqual(self.cli(root, '--rebuild').returncode, 0)
            before = source.read_bytes()
            self.note(root, 'old.md', 'retired')
            self.note(root, 'new.md', "O'Brien")
            self.assertEqual(self.cli(root, '--upsert', str(new)).returncode, 0)
            self.assertEqual(source.read_bytes(), before)
            self.assertEqual(self.rows(root)[1], [('brain/source.md', 'brain/new.md', 'wikilink')])
            self.note(root, 'empty.md', '\nwiki_key: later')
            mapping = indexer.build_slug_map(tmp)
            self.assertNotIn('wiki_key: later', mapping)
            self.assertNotIn('later', mapping)


if __name__ == '__main__':
    unittest.main()
