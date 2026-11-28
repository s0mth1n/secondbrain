"""Human explanations of directed source/sink counts match analysis."""
import importlib.util
from pathlib import Path
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
spec = importlib.util.spec_from_file_location('direction_health', EXEC / 'graph-health.py')
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)


class GraphHealthDirectionLabelTests(unittest.TestCase):
    def test_asymmetric_directed_graph_uses_correct_labels(self):
        for reversed_edges in (False, True):
            with self.subTest(reversed_edges=reversed_edges):
                nodes = ['brain/a.md', 'brain/b.md', 'brain/c.md']
                edges = [('brain/a.md', 'brain/c.md', 'references'),
                         ('brain/b.md', 'brain/c.md', 'references')]
                if reversed_edges:
                    edges = [(b, a, r) for a, b, r in edges]
                result = health.analyse(nodes, edges, knowledge_only=True,
                                        drop_boilerplate=True, nswap=0, iters=0)
                expected_sinks = nodes[:2] if reversed_edges else nodes[2:]
                expected_sources = nodes[2:] if reversed_edges else nodes[:2]
                self.assertEqual(result['sinks'], expected_sinks)
                self.assertEqual(result['sources'], expected_sources)
                lines = [line.strip() for line in health.render(result).splitlines()]
                self.assertIn(f'sinks (out=0, in>0)   {len(expected_sinks)}', lines)
                self.assertIn(f'sources (in=0, out>0) {len(expected_sources)}', lines)


if __name__ == '__main__':
    unittest.main()
