"""Mermaid uses full graph identity, with labels inert in quoted strings."""
import importlib.util
from pathlib import Path
import re
import unittest

spec = importlib.util.spec_from_file_location('render_lineage', Path(__file__).resolve().parents[1] / 'execution' / 'lineage.py')
lineage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lineage)


class LineageRenderTests(unittest.TestCase):
    def test_distinct_ids_and_states_for_colliding_basenames_and_punctuation(self):
        paths = ['brain/root.md', 'notes/shared.md', 'decisions/shared.md', 'notes/a-b.md', 'notes/a_b.md']
        nodes = {p: {'title': p, 'truth_state': 'superseded' if p.startswith('decisions') else 'active'} for p in paths}
        edges = [{'source': paths[0], 'target': p, 'rel': 'references'} for p in paths[1:]]
        text = lineage.format_mermaid(nodes, edges, paths[0])
        declarations = re.findall(r'^    (n\d+)\["', text, re.M)
        self.assertEqual(len(declarations), 5)
        self.assertEqual(len(set(declarations)), 5)
        for src, tgt in re.findall(r'^    (n\d+) -- .* --> (n\d+)$', text, re.M):
            self.assertIn(src, declarations)
            self.assertIn(tgt, declarations)
        self.assertEqual(len(re.findall(r'^    class n\d+ ', text, re.M)), 5)
        self.assertEqual(text, lineage.format_mermaid(dict(reversed(list(nodes.items()))), edges, paths[0]))

    def test_label_syntax_is_encoded_no_extra_statements_or_fences(self):
        nodes = {'root': {'title': 'Hub'}, 'target': {'title': 'Note "quoted" [bracket] <b>HTML</b> & #;\n```', 'truth_state': 'stale'}}
        edges = [{'source': 'root', 'target': 'target', 'rel': 'ref "];\n n999[Injected] %% <b>Hi</b>'}]
        text = lineage.format_mermaid(nodes, edges, 'root')
        self.assertEqual(text.count('```'), 2)
        self.assertEqual(len(re.findall(r'^    n\d+\["', text, re.M)), 2)
        self.assertEqual(len(re.findall(r'^    n\d+ -- ', text, re.M)), 1)
        self.assertNotIn('<b>', text)
        self.assertNotIn('n999[Injected]', text)
        for entity in ['#34;', '#91;', '#93;', '#60;', '#62;', '#96;']:
            self.assertIn(entity, text)

    def test_legacy_edge_endpoint_missing_metadata_declared_and_deduped(self):
        edges = [{'source': 'root', 'target': 'unknown', 'rel': 'references'}] * 2
        text = lineage.format_mermaid({'root': {'title': 'Root'}}, edges, 'root')
        self.assertIn('["unknown"]', text)
        self.assertEqual(len(re.findall(r'^    n\d+ -- ', text, re.M)), 1)


if __name__ == '__main__':
    unittest.main()
