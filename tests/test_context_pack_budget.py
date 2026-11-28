"""The full graph context response, not only note bodies, fits its character cap."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
CAP = 14000


class ContextPackBudgetTests(unittest.TestCase):
    def pack(self, root, start, hops=2, nodes=20):
        return subprocess.run(['bash', str(EXEC / 'context-pack.sh'), start,
                               '--hops', str(hops), '--max-nodes', str(nodes)],
                              env=dict(os.environ, SECOND_BRAIN_DIR=str(root)),
                              text=True, capture_output=True, timeout=5)

    def test_chain_full_output_is_capped_including_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'brain').mkdir()
            for i in range(10):
                links = 'links:\n  - target: brain/n%d.md\n    rel: references\n' % (i+1) if i<9 else ''
                (root / ('brain/n%d.md' % i)).write_text('---\n' + links + '---\n' + '界' * 2000)
            p = self.pack(root, 'brain/n0.md', hops=12)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(len(p.stdout), CAP)
            self.assertTrue(p.stdout.endswith('... [ContextPack reached character ceiling; node content may be partial or entirely omitted]\n'))
            self.assertIn('## Graph Edges', p.stdout)
            self.assertIn('## Nodes Content', p.stdout)
            self.assertIn('界', p.stdout)

    def test_edge_overhead_alone_counts_toward_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'brain').mkdir()
            name = 'z' * 190
            links = ''.join('  - target: brain/%s%d.md\n    rel: references\n' % (name,i) for i in range(80))
            (root / 'brain/start.md').write_text('---\nlinks:\n' + links + '---\nSmallBody')
            for i in range(80):
                (root / ('brain/%s%d.md' % (name,i))).write_text('---\ntitle: Small\n---\nTinyBody')
            p = self.pack(root, 'brain/start.md', hops=1, nodes=1)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertLessEqual(len(p.stdout), CAP)
            self.assertIn('character ceiling; node content may be partial or entirely omitted', p.stdout)
            self.assertIn('Nodes traversed: 1 (max 1)', p.stdout)
            self.assertNotIn('Nodes included:', p.stdout)
            self.assertNotIn('### Node:', p.stdout)

    def test_small_pack_is_complete_and_untruncated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'brain').mkdir()
            (root / 'brain/one.md').write_text('---\ntitle: One\n---\nUniqueSmallMarker')
            p = self.pack(root, 'brain/one.md')
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertLess(len(p.stdout), CAP)
            self.assertIn('UniqueSmallMarker', p.stdout)
            self.assertIn('Nodes traversed: 1 (max 20), Hops: 2', p.stdout)
            self.assertNotIn('Nodes included:', p.stdout)
            self.assertIn('<!-- Estimated token volume:', p.stdout)
            self.assertNotIn('ceiling', p.stdout)
            legacy_block = '### Node: brain/one.md\n> ``\n\nUniqueSmallMarker\n'
            expected = ('# ContextPack (Generated from brain/one.md)\n'
                        'Nodes traversed: 1 (max 20), Hops: 2\n\n'
                        '## Graph Edges\n\n## Nodes Content\n' + legacy_block +
                        '\n\n<!-- Estimated token volume: ~%d tokens -->\n' % (len(legacy_block) // 4))
            self.assertEqual(p.stdout, expected)


if __name__ == '__main__': unittest.main()
