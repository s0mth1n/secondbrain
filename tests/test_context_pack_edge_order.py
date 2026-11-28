"""Rendered edge deduplication preserves discovery order across hash seeds."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'

class ContextPackEdgeOrderTests(unittest.TestCase):
    def test_hashseed_independent_first_seen_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain';d.mkdir()
            (d/'start.md').write_text('---\nlinks:\n  - target: second\n    rel: references\n  - target: first\n    rel: supersedes\n  - target: second\n  - "[[third]]"\n---\nStart')
            for name in ['first','second','third']:(d/(name+'.md')).write_text('---\nlinks:\n  - target: start\n---\n'+name)
            before={p.name:p.read_bytes() for p in d.iterdir()};outputs=[]
            for seed in [1,2,3,17,99]:
                r=subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/start.md'],env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PYTHONHASHSEED=str(seed)),text=True,capture_output=True)
                self.assertEqual(r.returncode,0,r.stderr);outputs.append(r.stdout)
            self.assertTrue(all(v==outputs[0] for v in outputs))
            edges=[v for v in outputs[0].splitlines() if v.startswith('- brain/')]
            self.assertEqual(edges,['- brain/start.md -> brain/first.md','- brain/start.md -> brain/second.md','- brain/start.md -> brain/third.md','- brain/first.md -> brain/start.md','- brain/second.md -> brain/start.md','- brain/third.md -> brain/start.md'])
            self.assertEqual({p.name:p.read_bytes() for p in d.iterdir()},before)

if __name__=='__main__':unittest.main()
