"""Strict shortlist uses the final merge's path tie-break before LIMIT."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class SearchStrictTieTests(unittest.TestCase):
    def seed(self, root):
        p = root / 'brain'; p.mkdir()
        for name in ('zeta', 'omega', 'beta', 'alpha'):
            (p / (name + '.md')).write_text('---\ntitle: Quartz record\ntruth_state: active\n---\nQuartz same evidence')
        subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(root)],
                       check=True, capture_output=True)

    def order(self, root, reverse):
        # Reinsert identical FTS records in both rowid orders, as can happen
        # with rebuild versus incremental replacement. Source/metadata unchanged.
        with sqlite3.connect(root / '.secondbrain/vault.fts5.db') as conn:
            rows = conn.execute('SELECT * FROM vault ORDER BY path ' + ('DESC' if reverse else 'ASC')).fetchall()
            conn.execute('DELETE FROM vault')
            conn.executemany('INSERT INTO vault VALUES (?,?,?,?,?,?,?)', rows)

    def search(self, root, limit, *flags):
        proc = subprocess.run(['bash', str(EXEC / 'search-fts.sh'), '--query', 'Quartz same',
                               '--limit', str(limit), '--format', 'json', *flags],
                              env=dict(os.environ, SECOND_BRAIN_DIR=str(root)),
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_equal_strict_scores_path_priority_independent_of_rowid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.seed(root)
            expected = [f'brain/{name}.md' for name in ('alpha', 'beta', 'omega', 'zeta')]
            for reverse in (True, False):
                self.order(root, reverse)
                for flags in ([], ['--strict'], ['--status', 'active'], ['--plane', 'institutional']):
                    for limit in (1, 2, 4):
                        with self.subTest(reverse=reverse, flags=flags, limit=limit):
                            rows = self.search(root, limit, *flags)
                            self.assertEqual([r['path'] for r in rows], expected[:limit])
                            self.assertEqual(len({r['score'] for r in rows}), 1)

    def test_score_priority_is_not_replaced_by_path_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.seed(root)
            (root / 'brain/zeta.md').write_text('---\ntitle: Quartz same\n---\nQuartz same')
            subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(root)],
                           check=True, capture_output=True)
            wide = self.search(root, 4, '--strict')
            self.assertEqual(wide[0]['path'], 'brain/zeta.md')
            self.assertLess(wide[0]['score'], wide[1]['score'])
            self.assertEqual(self.search(root, 1, '--strict'), wide[:1])


if __name__ == '__main__':
    unittest.main()
