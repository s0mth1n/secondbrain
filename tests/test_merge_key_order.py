"""Fixed ordered merge inputs must not change bytes across Python hash seeds."""
from pathlib import Path
import tempfile,subprocess,os,unittest,sys
import yaml
DRIVER=Path(__file__).resolve().parents[1]/'execution/merge-driver-frontmatter.sh'
class MergeKeyOrderTests(unittest.TestCase):
 def run_merges(self,base,ours,theirs):
  outputs=[]
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp)
   for n,s in [('base',base),('ours',ours),('theirs',theirs)]: (r/n).write_text(s)
   for seed in ('1','2','3','4'):
    p=subprocess.run(['bash',str(DRIVER),*[str(r/n) for n in ('base','ours','theirs','out')]],env=dict(os.environ,HOME=tmp,SB_MERGE_PYTHON=sys.executable,PYTHONHASHSEED=seed),capture_output=True,text=True,timeout=10);outputs.append((p.returncode,(r/'out').read_text(),p.stderr))
  return outputs
 def fm(self,text):return '---\n'+text+'---\nBody\n---\nTail\n'
 def test_added_and_nested_keys_stable_across_hash_seeds(self):
  base=self.fm('title: Same\n');ours=self.fm('title: Same\na: 1\nb: 2\nnested:\n  first: 1\n');theirs=self.fm('title: Same\nc: 3\nd: 4\nnested:\n  second: 2\n');results=self.run_merges(base,ours,theirs);self.assertTrue(all(rc==0 for rc,_,_ in results));self.assertEqual(len({text for _,text,_ in results}),1);text=results[0][1];fm=yaml.safe_load(text.split('---\n')[1]);self.assertEqual(list(fm),['title','a','b','nested','c','d']);self.assertEqual(list(fm['nested']),['first','second']);self.assertTrue(text.endswith('Body\n---\nTail\n'))
 def test_lists_keep_ours_then_theirs_dedup_order_and_values(self):
  base=self.fm('title: Same\ntags: [base]\n');ours=self.fm('title: Same\ntags: [one, shared]\n');theirs=self.fm('title: Same\ntags: [two, shared]\n');results=self.run_merges(base,ours,theirs);self.assertEqual(len({text for _,text,_ in results}),1)
  for rc,text,err in results:self.assertEqual(rc,0,err);self.assertEqual(yaml.safe_load(text.split('---\n')[1])['tags'],['one','shared','two'])
 def test_conflict_remains_a_conflict(self):
  results=self.run_merges(self.fm('title: Base\n'),self.fm('title: Ours\n'),self.fm('title: Theirs\n'))
  for rc,text,err in results:self.assertEqual(rc,1);self.assertIn('CONFLICT in frontmatter at title',err);self.assertIn('title: Ours',text);self.assertIn('title: Theirs',text)
if __name__=='__main__':unittest.main()
