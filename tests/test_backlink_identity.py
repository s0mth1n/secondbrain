"""Backlink target identities must not collapse to a basename or SQL pattern."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class BacklinkIdentityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.env = dict(os.environ, SECOND_BRAIN_DIR=str(self.root))
        for name,title in [('a/item','Alpha'),('b/item','Beta'),('wild/a_b%','Literal'),('wild/axbX','Other'),('lonely','Lonely')]:
            self.note(name, '---\ntitle: ' + title + '\n---\nBody')
        self.note('source-a', '[[brain/a/item]]')
        self.note('source-b', '[[brain/b/item|Beta alias]]')
        self.note('source-wild', '[[brain/wild/a_b%]]')
        self.note('source-other', '[[brain/wild/axbX]]')
        self.note('source-substring', '[[brain/b/item-extra]]')

    def note(self,name,text):
        p = self.root / ('brain/' + name + '.md')
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def build(self):
        p = subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(self.root)], env=self.env, capture_output=True, text=True, timeout=5)
        self.assertEqual(p.returncode, 0, p.stderr)

    def run_backlinks(self,target):
        return subprocess.run(['bash', str(EXEC / 'backlinks.sh'), target], env=self.env, capture_output=True, text=True, timeout=5)

    def test_exact_paths_and_literal_wildcards_index_and_fallback(self):
        for indexed in [False,True]:
            if indexed:self.build()
            with self.subTest(indexed=indexed):
                for query in ['brain/b/item.md','brain/b/item','b/item','[[brain/b/item]]',
                              './brain/b/item.md', 'brain/a/../b/item.md',
                              str(self.root / 'brain/b/item.md'), str(self.root / 'brain/b/item')]:
                    p = self.run_backlinks(query)
                    self.assertEqual(p.returncode, 0, p.stderr)
                    self.assertIn('brain/source-b.md',p.stdout)
                    self.assertNotIn('brain/source-a.md',p.stdout)
                    self.assertNotIn('brain/source-substring.md',p.stdout)
                    if indexed:self.assertIn('[[Beta]]',p.stdout)
                for query in ['brain/wild/a_b%.md','a_b%']:
                    p = self.run_backlinks(query)
                    self.assertEqual(p.returncode, 0, p.stderr)
                    self.assertIn('brain/source-wild.md',p.stdout)
                    self.assertNotIn('brain/source-other.md',p.stdout)
                p = self.run_backlinks('item')
                self.assertEqual(p.returncode,2)
                self.assertEqual(p.stdout,'')
                self.assertIn('Ambiguous note',p.stderr)
                p = self.run_backlinks('missing/item')
                self.assertEqual(p.returncode,0,p.stderr)
                self.assertIn('No incoming backlinks',p.stdout)
                self.assertNotIn('brain/source-a.md',p.stdout)

    def test_outside_and_unsupported_query_forms_are_explicit_errors(self):
        for indexed in [False, True]:
            if indexed:self.build()
            for query in ['../item.md', str(self.root.parent / 'item.md'), '.', 'brain\\b\\item.md']:
                with self.subTest(indexed=indexed, query=query):
                    p = self.run_backlinks(query)
                    self.assertEqual(p.returncode,2)
                    self.assertEqual(p.stdout,'')
                    self.assertTrue('outside' in p.stderr or 'Unsupported' in p.stderr,p.stderr)

    def test_outside_incoming_links_do_not_borrow_basename_identity(self):
        self.note('outside-reference', '[[../item.md]]\n[[/somewhere/item.md]]')
        p = self.run_backlinks('brain/b/item.md')
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertIn('brain/source-b.md',p.stdout)
        self.assertNotIn('outside-reference',p.stdout)

    def test_fallback_ambiguous_incoming_refuses_instead_of_attributing(self):
        self.note('ambiguous', '[[item]]')
        p = self.run_backlinks('brain/b/item.md')
        self.assertEqual(p.returncode,2)
        self.assertEqual(p.stdout,'')
        self.assertIn('Ambiguous incoming link',p.stderr)

    def test_ready_index_zero_edges_is_not_substring_fallback(self):
        self.note('source-lonelyish', '[[lonely-extra]]')
        self.build()
        p = self.run_backlinks('lonely')
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertIn('via SQLite Graph',p.stdout)
        self.assertIn('No incoming backlinks',p.stdout)
        self.assertNotIn('source-lonelyish',p.stdout)
        db = self.root / '.secondbrain/vault.fts5.db'
        before = db.read_bytes()
        self.run_backlinks('lonely')
        self.assertEqual(before,db.read_bytes())

    def test_unique_root_exact_priority_and_semantic_dedup(self):
        self.note('item','---\ntitle: Root\n---\nRoot')
        self.note('root-ref','---\nlinks:\n  - target: brain/item.md\n    rel: references\n---\n[[brain/item]]')
        self.build()
        p = self.run_backlinks('brain/item')
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertIn('[[Root]]',p.stdout)
        self.assertIn('Found 1 referencing edge(s)',p.stdout)
        self.assertIn('Relation: `references`',p.stdout)
        self.assertNotIn('source-a',p.stdout)

    def test_corrupt_database_falls_back_to_literal_disk_lookup(self):
        db = self.root / '.secondbrain/vault.fts5.db'
        db.parent.mkdir()
        db.write_bytes(b'not sqlite')
        p = self.run_backlinks('brain/b/item.md')
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertIn('brain/source-b.md',p.stdout)
        self.assertNotIn('brain/source-a.md',p.stdout)
        self.assertEqual(db.read_bytes(), b'not sqlite')


if __name__ == '__main__':unittest.main()
