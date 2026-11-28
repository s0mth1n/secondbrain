"""Reciprocity retains typed, duplicate, self-loop and filter semantics."""
import importlib.util
from pathlib import Path
import random
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
spec = importlib.util.spec_from_file_location('reciprocal_health', EXEC / 'graph-health.py')
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)


class GraphHealthReciprocityTests(unittest.TestCase):
    def test_typed_edges_duplicates_self_loops_and_filters_match_legacy_formula(self):
        nodes = ['brain/a.md', 'brain/b.md', 'brain/c.md', 'INDEX.md', 'context/projects/x.md']
        fixtures = [[], [('brain/a.md', 'brain/b.md', 'references')],
                    [('brain/a.md', 'brain/b.md', 'references'),
                     ('brain/b.md', 'brain/a.md', 'supports')],
                    [('brain/a.md', 'brain/a.md', 'references')]]
        rng = random.Random(71)
        choices = [(a, b, r) for a in nodes + ['brain/missing.md']
                   for b in nodes + ['brain/missing.md'] for r in ('references', 'supports')]
        fixtures.extend([rng.choices(choices, k=k) for k in (5, 20, 50, 200)])
        for fixture in fixtures:
            for knowledge_only in (False, True):
                for drop_boilerplate in (False, True):
                    with self.subTest(edges=len(fixture), knowledge=knowledge_only, drop=drop_boilerplate):
                        _, kept = health.build(nodes, fixture, knowledge_only=knowledge_only,
                                               drop_boilerplate=drop_boilerplate)
                        expected = round(sum(1 for a, b, r in kept if (b, a, r) in
                                             set((x, y, rel) for x, y, rel in kept)) / len(kept), 3) if kept else 0.0
                        result = health.analyse(nodes, fixture, knowledge_only=knowledge_only,
                                                drop_boilerplate=drop_boilerplate, nswap=0, iters=0)
                        self.assertEqual(result['reciprocal_ratio'], expected)


if __name__ == '__main__':
    unittest.main()
