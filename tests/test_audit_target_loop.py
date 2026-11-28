"""Qualified symlink loops report policy issues and do not abort later edges."""
from pathlib import Path
import subprocess,tempfile,unittest
SCRIPT=Path(__file__).resolve().parents[1]/'execution/audit-edges.sh'
class AuditTargetLoopTests(unittest.TestCase):
 def test_loop_diagnostic_and_remaining_edges(self):
  for shape in ['self','pair','ancestor']:
   for target in ['loop','loop.md','./loop.md']:
    with self.subTest(shape=shape,target=target),tempfile.TemporaryDirectory() as d:
     v=Path(d);b=v/'brain';b.mkdir()
     if shape=='self':(v/'loop.md').symlink_to('loop.md')
     elif shape=='pair':(v/'loop.md').symlink_to('other.md');(v/'other.md').symlink_to('loop.md')
     else:(v/'cycle').symlink_to('cycle');(v/'loop.md').symlink_to('cycle/child.md')
     (v/'good.md').write_text('# Good\n');note=b/'source.md';fm='---\nlinks:\n'
     for t in [target,'good','missing']:fm+='  - target: '+t+'\n    rel: references\n    source_id: fixture\n    confidence: 1\n    valid_from: 2026-01-01\n'
     note.write_text(fm+'---\nBody\n');raw=note.read_bytes();x=subprocess.run(['bash',str(SCRIPT),str(b)],capture_output=True,text=True,timeout=3);self.assertEqual(x.returncode,1,x.stdout+x.stderr);self.assertEqual(x.stderr,'');self.assertNotIn('Traceback',x.stdout);self.assertIn('Typed edges: 3',x.stdout);self.assertIn('target not found: '+target,x.stdout);self.assertIn('target not found: missing',x.stdout);self.assertIn('Found 2 edge policy issue(s)',x.stdout);self.assertEqual(note.read_bytes(),raw)
if __name__=='__main__':unittest.main()
