"""Relaxed shortlist preserves existing plane priority before its candidate cap."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class SearchRelaxedPlaneTests(unittest.TestCase):
    def seed(self, root):
        notes = {f'tasks/meta{i}.md': ('QuartzProject', 'QuartzProject') for i in range(8)}
        notes.update({'brain/institutional.md': ('Durable decision', 'QuartzProject ' + 'background ' * 100),
                      'context/procedural.md': ('Procedure', 'QuartzProject ' + 'background ' * 50)})
        for rel, (title, body) in notes.items():
            p = root / rel; p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('---\ntitle: ' + title + '\ntruth_state: active\n---\n' + body)
        subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(root)],
                       check=True, capture_output=True)

    def search(self, root, limit, *flags, query='QuartzProject MissingTerm'):
        p = subprocess.run(['bash', str(EXEC / 'search-fts.sh'), '--query', query, '--format', 'json',
                            '--limit', str(limit), *flags], env=dict(os.environ, SECOND_BRAIN_DIR=str(root)),
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_or_only_shortlist_keeps_institutional_then_procedural_before_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.seed(root)
            expected = ['brain/institutional.md', 'context/procedural.md']
            wide = self.search(root, 20)
            self.assertEqual([r['path'] for r in wide[:2]], expected)
            for limit in (1, 2):
                for flags in ([], ['--status', 'all'], ['--status', 'active']):
                    with self.subTest(limit=limit, flags=flags):
                        self.assertEqual([r['path'] for r in self.search(root, limit, *flags)], expected[:limit])

    def test_below_floor_institutional_candidates_do_not_consume_relaxed_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            notes = {'brain/strict.md': ('Strong match', 'alpha beta')}
            notes.update({f'brain/weak{i}.md': ('Weak memory', 'alpha ' + 'padding ' * 100000)
                          for i in range(6)})
            notes.update({f'tasks/meta{i}.md': ('alpha', 'alpha') for i in range(4)})
            # Background notes make alpha non-ubiquitous; otherwise BM25 is tiny
            # and all relaxed candidates can legitimately fail the existing floor.
            notes.update({f'tasks/background{i}.md': ('Background', 'unrelated') for i in range(100)})
            for rel, (title, body) in notes.items():
                p = root / rel; p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text('---\ntitle: ' + title + '\n---\n' + body)
            subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(root)],
                           check=True, capture_output=True)
            rows = self.search(root, 2, query='alpha beta')
            self.assertEqual([r['path'] for r in rows], ['brain/strict.md', 'tasks/meta0.md'])
            self.assertGreater(abs(rows[1]['score']), max(.001, abs(rows[0]['score']) * .05))
            self.assertEqual([r['path'] for r in self.search(root, 2, '--strict', query='alpha beta')],
                             ['brain/strict.md'])
            # Explicit institutional-only selection still has no eligible refill.
            self.assertEqual([r['path'] for r in self.search(root, 2, '--plane', 'institutional',
                                                            query='alpha beta')], ['brain/strict.md'])

    def test_strict_and_singleterm_controls_keep_existing_plane_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.seed(root)
            self.assertEqual(self.search(root, 1, '--strict'), [])
            for flags in ([], ['--strict']):
                rows = self.search(root, 1, *flags, query='QuartzProject')
                self.assertEqual([r['path'] for r in rows], ['brain/institutional.md'])
            self.assertEqual(self.search(root, 1, query='AbsentOne AbsentTwo'), [])

    def test_explicit_plane_filter_and_equal_score_path_tiebreak(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.seed(root)
            for plane, path in [('institutional', 'brain/institutional.md'),
                                ('procedural', 'context/procedural.md'), ('meta', 'tasks/meta0.md')]:
                for _ in range(2):
                    self.assertEqual([r['path'] for r in self.search(root, 1, '--plane', plane)], [path])
            rows = self.search(root, 3, '--plane', 'meta')
            self.assertEqual([r['path'] for r in rows], [f'tasks/meta{i}.md' for i in range(3)])


if __name__ == '__main__':
    unittest.main()
