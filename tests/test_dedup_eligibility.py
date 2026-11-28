"""Capture advisory eligibility before its result cap, without lifecycle policy changes."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import dedup


class DedupEligibilityTests(unittest.TestCase):
    def make_index(self, root, notes):
        for rel, title, state in notes:
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('---\ntitle: ' + title + '\ntruth_state: ' + state + '\n---\nquartz related evidence')
        subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(root)],
                       check=True, capture_output=True)
        return str(root / '.secondbrain/vault.fts5.db')

    def test_readme_basenames_excluded_but_not_ordinary_names_or_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            notes = [(p, 'quartz ' + str(i), state) for i, (p, state) in enumerate([
                ('brain/README.md', 'current'), ('brain/n/ReAdMe.md', 'current'),
                ('brain/n/readme-guide.md', 'current'), ('brain/n/ctx.md', 'superseded'),
                ('brain/n/old.md', 'deprecated'), ('brain/n/custom.md', 'proposed'),
                ('context/a.md', 'current'), ('Brain/n/wrong-plane.md', 'current')])]
            db = self.make_index(root, notes)
            result = dedup.find_duplicates('quartz proposed', db_path=db, limit=50)
            self.assertEqual({r['path'] for r in result['similar']}, {
                'brain/n/readme-guide.md', 'brain/n/ctx.md', 'brain/n/old.md', 'brain/n/custom.md'})
            hard = dedup.find_duplicates('quartz 0', db_path=db)
            self.assertIn('brain/README.md', [r['path'] for r in hard['hard']])

    def test_ineligible_and_excluded_hits_do_not_consume_limit(self):
        for category in ('context', 'readme', 'hard', 'excluded'):
            with self.subTest(category=category), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                # Identical FTS ranks preserve insertion order, putting crowd first.
                paths = {'context': 'context/a.md', 'readme': 'brain/README.md',
                         'hard': 'brain/n/hard.md', 'excluded': 'brain/n/excluded.md'}
                title = 'quartz proposed' if category == 'hard' else 'quartz candidate'
                db = self.make_index(root, [(paths[category], title, 'current'),
                                           ('brain/n/valid.md', 'quartz candidate', 'current')])
                before = Path(db).read_bytes()
                result = dedup.find_duplicates('quartz proposed', db_path=db, limit=1,
                    exclude_path=paths[category] if category == 'excluded' else None)
                self.assertEqual([r['path'] for r in result['similar']], ['brain/n/valid.md'])
                self.assertEqual(result['similar'][0]['rank'], 1)
                self.assertEqual(Path(db).read_bytes(), before)

    def test_bm25_order_cap_and_legacy_negative_limit(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = self.make_index(root, [(f'brain/n/{i}.md', 'quartz ' * i + 'candidate', 'current')
                                        for i in range(1, 7)])
            conn = sqlite3.connect(db)
            expected = [r[0] for r in conn.execute(
                'SELECT path FROM vault WHERE vault MATCH ? ORDER BY bm25(vault)', ('"quartz" OR "proposed"',))]
            conn.close()
            for limit in (0, 1, 3, 20, -1):
                with self.subTest(limit=limit):
                    rows = dedup.find_duplicates('quartz proposed', db_path=db, limit=limit)['similar']
                    self.assertEqual([r['path'] for r in rows], expected if limit < 0 else expected[:limit])
                    self.assertEqual([r['rank'] for r in rows], list(range(1, len(rows) + 1)))

    def test_all_ineligible_zero_and_missing_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = self.make_index(root, [('context/a.md', 'quartz candidate', 'current')])
            self.assertEqual(dedup.find_duplicates('quartz proposed', db_path=db)['similar'], [])
            self.assertEqual(dedup.find_duplicates('quartz proposed', db_path=db, limit=0)['similar'], [])
            self.assertEqual(dedup.find_duplicates('quartz proposed', db_path=str(root/'absent')),
                             {'hard': [], 'similar': []})


if __name__ == '__main__':
    unittest.main()
