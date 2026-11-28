"""Ambiguous substring verification refuses before changing any note or index."""
from pathlib import Path
import os,subprocess,tempfile,unittest
E=Path(__file__).resolve().parents[1]/'execution'
class VerifyAmbiguityTests(unittest.TestCase):
 def invoke(self,root,target):return subprocess.run(['bash',str(E/'verify-note.sh'),str(target)],capture_output=True,text=True,timeout=10,env=dict(os.environ,SECOND_BRAIN_DIR=str(root),GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'"))
 def test_multiple_matches_small_and_large_do_not_mutate(self):
  for count in (2,2000):
   with self.subTest(count=count),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);notes=root/'brain/notes';notes.mkdir(parents=True);subprocess.run(['git','init','-q',tmp],check=True,capture_output=True)
    for i in range(count):(notes/('candidate-'+str(i).zfill(5)+'x'*80+'.md')).write_text('---\ntitle: Example\nverified: []\n---\nBody\n')
    before={p.name:p.read_bytes() for p in notes.iterdir()};r=self.invoke(root,'candidate');self.assertEqual(r.returncode,2,r.stdout+r.stderr);self.assertEqual(r.stdout,'');self.assertIn('Substring match is ambiguous or includes a newline',r.stderr);self.assertIn('exact note path',r.stderr);self.assertEqual({p.name:p.read_bytes() for p in notes.iterdir()},before);self.assertFalse((root/'.git/index').exists())
 def test_unique_fallback_and_explicit_path_remain_usable(self):
  for explicit in (False,True):
   with self.subTest(explicit=explicit),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);notes=root/'brain/notes';notes.mkdir(parents=True);subprocess.run(['git','init','-q',tmp],check=True,capture_output=True)
    p=notes/'candidate-one.md';p.write_text('---\ntitle: Example\nverified: []\n---\nBody\n')
    if explicit:(notes/'candidate-two.md').write_text('---\nverified: []\n---\nOther\n')
    r=self.invoke(root,p if explicit else 'candidate');self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertIn('human/lev',p.read_text())
    if explicit:self.assertNotIn('human/lev',(notes/'candidate-two.md').read_text())
if __name__=='__main__':unittest.main()
