"""Tag filtering is an existing substring selector, not a SQL LIKE program."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class SearchLiteralTagTests(unittest.TestCase):
    def seed(self, root):
        notes = {'literal': 'ops_team', 'lookalike': 'opsXteam', 'percent': 'ops%team',
                 'slash': r'ops\team', 'plain': 'ordinary', 'substring': 'prefixops_teamsuffix'}
        for name, tag in notes.items():
            p = root / 'brain/notes' / (name + '.md'); p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('---\ntitle: ' + name + '\ntags: [' + tag + ']\n---\nLiteralTagProbeToken')
        subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(root)],
                       check=True, capture_output=True)

    def search(self, root, tag, *flags):
        p = subprocess.run(['bash', str(EXEC / 'search-fts.sh'), '--query', 'LiteralTagProbeToken',
                            '--tag', tag, '--format', 'json', '--limit', '50', *flags],
                           env=dict(os.environ, SECOND_BRAIN_DIR=str(root)), capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_literal_wildcards_preserve_substring_and_case_behavior(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.seed(root)
            for tag, names in [('ops_team', {'literal', 'substring'}), ('OPS_TEAM', {'literal', 'substring'}),
                               ('ops%team', {'percent'}), ('%', {'percent'}), ('_', {'literal', 'substring'}),
                               (r'ops\team', {'slash'}), ('ops', {'literal', 'substring', 'lookalike', 'percent', 'slash'}),
                               ("' OR 1=1 --", set())]:
                for flags in ([], ['--strict'], ['--status', 'all']):
                    with self.subTest(tag=tag, flags=flags):
                        rows = self.search(root, tag, *flags)
                        self.assertEqual({Path(r['path']).stem for r in rows}, names)

    def test_graph_neighbors_apply_identical_literal_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.seed(root)
            with sqlite3.connect(root / '.secondbrain/vault.fts5.db') as conn:
                conn.execute("UPDATE vault SET content='GraphOnlyNeighbor' WHERE path!='brain/notes/literal.md'")
                for name in ('substring', 'lookalike', 'percent', 'slash'):
                    conn.execute('INSERT INTO edges(source_path,target_path,rel) VALUES(?,?,?)',
                                 ('brain/notes/literal.md', f'brain/notes/{name}.md', 'related'))
            rows = self.search(root, 'ops_team', '--hops', '1')
            self.assertEqual({Path(r['path']).stem for r in rows}, {'literal', 'substring'})
            self.assertEqual([r['hop'] for r in rows if Path(r['path']).stem == 'substring'], [1])


if __name__ == '__main__':
    unittest.main()
