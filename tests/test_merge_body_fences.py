"""Markdown thematic fences in the body must survive a frontmatter merge."""
from pathlib import Path
import tempfile,subprocess,os,unittest,sys
DRIVER=Path(__file__).resolve().parents[1]/'execution/merge-driver-frontmatter.sh'
class MergeBodyFenceTests(unittest.TestCase):
 def merge(self,base,ours,theirs):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp)
   for n,s in [('base',base),('ours',ours),('theirs',theirs)]: (r/n).write_text(s)
   p=subprocess.run(['bash',str(DRIVER),str(r/'base'),str(r/'ours'),str(r/'theirs'),str(r/'result')],env=dict(os.environ,HOME=tmp,SB_MERGE_PYTHON=sys.executable),capture_output=True,text=True,timeout=10)
   return p,(r/'result').read_text()
 def test_identical_body_keeps_every_separator_and_following_line(self):
  for body in ('Before\n---\nAfter\n','---\nAfter\n---\nEnd\n','Before\n---\nAfter\n---\nEnd\n','```yaml\n---\nkey: value\n---\n```\nEnd\n'):
   for front in (('---\ntitle: Same\n---\n',) if body.startswith('---') else ('---\ntitle: Same\n---\n','')):
    with self.subTest(body=body,front=front):
     p,out=self.merge(front+body,front+body,front+body);self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(out,front+body)
 def test_disjoint_pre_and_post_separator_body_edits(self):
  base='---\ntitle: Same\n---\nBefore\n---\nAfter\nEnd\n';ours=base.replace('Before','Before edited');theirs=base.replace('After','After edited');p,out=self.merge(base,ours,theirs);self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(out,theirs.replace('Before','Before edited'))
 def test_post_separator_conflict_is_reported_not_dropped(self):
  base='---\ntitle: Same\n---\nBefore\n---\nAfter\nEnd\n';p,out=self.merge(base,base.replace('After','Ours changed'),base.replace('After','Theirs changed'));self.assertEqual(p.returncode,1);self.assertIn('<<<<<<<',out);self.assertIn('Ours changed',out);self.assertIn('Theirs changed',out);self.assertIn('Before\n---\n',out)
if __name__=='__main__':unittest.main()
