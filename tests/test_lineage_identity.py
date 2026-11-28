"""Lineage must not merge distinct note identities through a basename."""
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
spec = importlib.util.spec_from_file_location('identity_lineage', EXEC / 'lineage.py')
lineage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lineage)


class LineageIdentityTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.conn.executescript('CREATE TABLE nodes(path TEXT PRIMARY KEY,title TEXT,type TEXT,truth_state TEXT,stale_after TEXT); CREATE TABLE edges(source_path TEXT,rel TEXT,target_path TEXT);')
        self.addCleanup(self.conn.close)

    def note(self, path, title=None):
        self.conn.execute('INSERT INTO nodes VALUES(?,?,?,?,?)', (path, title or path, 'Concept', 'active', ''))

    def edge(self, src, tgt):
        self.conn.execute('INSERT INTO edges VALUES(?,?,?)', (src, 'references', tgt))

    def test_exact_path_does_not_collect_duplicate_basename_edges(self):
        for p in ['notes/shared.md', 'decisions/shared.md', 'notes/a.md', 'notes/b.md']:
            self.note(p)
        self.edge('notes/shared.md', 'notes/a.md')
        self.edge('decisions/shared.md', 'notes/b.md')
        self.edge('notes/b.md', 'decisions/shared.md')
        nodes, edges, root = lineage.trace_graph(self.conn, 'notes/shared.md', 2)
        self.assertEqual(root, 'notes/shared.md')
        self.assertEqual(set(nodes), {'notes/shared.md', 'notes/a.md'})
        self.assertEqual(edges, [{'source': root, 'rel': 'references', 'target': 'notes/a.md'}])
        with self.assertRaises(lineage.AmbiguousNodeError):
            lineage.trace_graph(self.conn, 'shared')

    def test_exact_path_and_extensionless_priority_over_title(self):
        self.note('shared.md', 'Root')
        self.note('notes/shared.md', 'shared')
        self.assertEqual(lineage.get_node_metadata(self.conn, 'shared')['path'], 'shared.md')
        self.assertEqual(lineage.get_node_metadata(self.conn, 'notes/shared')['path'], 'notes/shared.md')
        self.assertEqual(lineage.get_node_metadata(self.conn, 'absent/shared.md')['truth_state'], 'unknown')

    def test_unique_shorthand_and_unique_literal_title_substring(self):
        self.note('notes/alpha.md', 'One 100% A_B Thing')
        self.note('notes/beta.md', 'Unrelated')
        for term in ['alpha', 'alpha.md', 'ALPHA', '[[alpha]]', '100%', 'A_B', 'one 100%']:
            self.assertEqual(lineage.get_node_metadata(self.conn, term)['path'], 'notes/alpha.md', term)
        self.assertEqual(lineage.get_node_metadata(self.conn, '%absent_')['truth_state'], 'unknown')
        self.note('notes/gamma.md', 'One more')
        with self.assertRaises(lineage.AmbiguousNodeError):
            lineage.get_node_metadata(self.conn, 'One')

    def test_literal_qualified_suffix_and_ambiguity(self):
        self.note('brain/notes/unique.md')
        self.note('brain/notes/a_b%.md')
        self.note('brain/notes/axbX.md')
        for term in ['notes/unique', 'notes/unique.md', 'NOTES/UNIQUE', 'notes/a_b%', 'notes/a_b%.md']:
            expected = 'brain/notes/a_b%.md' if 'a_b%' in term else 'brain/notes/unique.md'
            self.assertEqual(lineage.get_node_metadata(self.conn, term)['path'], expected)
        self.assertEqual(lineage.get_node_metadata(self.conn, 'absent/unique')['truth_state'], 'unknown')
        self.note('other/notes/unique.md')
        for term in ['notes/unique', 'notes/unique.md']:
            with self.assertRaises(lineage.AmbiguousNodeError):
                lineage.get_node_metadata(self.conn, term)
        self.note('notes/unique.md')
        self.assertEqual(lineage.get_node_metadata(self.conn, 'notes/unique')['path'], 'notes/unique.md')

    def test_wildcard_path_literals_do_not_match_other_nodes(self):
        self.note('notes/a_b.md')
        self.note('notes/axb.md')
        self.edge('notes/axb.md', 'notes/x.md')
        self.assertEqual(lineage.get_node_metadata(self.conn, 'a_b')['path'], 'notes/a_b.md')
        self.assertEqual(lineage.find_edges(self.conn, 'notes/a_b.md'), ([], []))
        self.note('notes/100%.md')
        self.assertEqual(lineage.get_node_metadata(self.conn, '100%')['path'], 'notes/100%.md')

    def test_unresolved_legacy_endpoints_keep_spelling_and_unknown_metadata(self):
        self.note('notes/root.md')
        self.note('notes/shared.md', 'Known shared')
        self.edge('notes/root.md', 'shared')
        self.edge('shared', 'missing/path.md')
        self.edge('notes/shared.md', 'unrelated')
        nodes, edges, _ = lineage.trace_graph(self.conn, 'notes/root.md', 3)
        self.assertEqual(set(nodes), {'notes/root.md', 'shared', 'missing/path.md'})
        self.assertEqual(nodes['shared']['truth_state'], 'unknown')
        self.assertEqual(len(edges), 2)
        self.assertNotIn('notes/shared.md', nodes)
        self.assertEqual(lineage.get_node_metadata(self.conn, 'shared', exact_only=True)['path'], 'shared')

    def test_exact_endpoint_preserves_odd_literal_identity(self):
        self.note('notes/root.md')
        self.note(' odd.md ')
        self.edge('notes/root.md', ' odd.md ')
        nodes, _, _ = lineage.trace_graph(self.conn, 'root')
        self.assertEqual(nodes[' odd.md ']['truth_state'], 'active')

    def test_cli_ambiguity_exit2_without_mutation_and_unique_json(self):
        self.note('notes/shared.md')
        self.note('decisions/shared.md')
        self.conn.commit()
        with tempfile.TemporaryDirectory() as temp:
            side = Path(temp) / '.secondbrain'; side.mkdir()
            db = side / 'vault.fts5.db'
            with sqlite3.connect(db) as target:
                self.conn.backup(target)
            before = db.read_bytes()
            env = dict(os.environ, SECOND_BRAIN_DIR=temp)
            cmd = [sys.executable, str(EXEC / 'lineage.py')]
            bad = subprocess.run(cmd + ['shared', '--json'], env=env, capture_output=True, text=True, timeout=5)
            self.assertEqual(bad.returncode, 2, bad.stderr)
            self.assertEqual(bad.stdout, '')
            self.assertIn('notes/shared.md', bad.stderr)
            self.assertIn('decisions/shared.md', bad.stderr)
            self.assertNotIn('Traceback', bad.stderr)
            good = subprocess.run(cmd + ['notes/shared.md', '--json'], env=env, capture_output=True, text=True, timeout=5)
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertEqual(json.loads(good.stdout)['root'], 'notes/shared.md')
            self.assertEqual(db.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
