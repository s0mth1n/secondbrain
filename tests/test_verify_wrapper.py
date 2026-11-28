"""The sb wrapper preserves ambiguity refusal; newline paths have honest diagnostics."""
from pathlib import Path
import os,subprocess,tempfile,unittest
E=Path(__file__).resolve().parents[1]/'execution'
class VerifyWrapperTests(unittest.TestCase):
 def test_ambiguity_and_newline_fallback_and_explicit_path(self):
  for shape in ('ambiguous','newline-fallback','newline-exact'):
   with self.subTest(shape=shape),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);notes=root/'brain/notes';notes.mkdir(parents=True);subprocess.run(['git','init','-q',tmp],check=True,capture_output=True)
    paths=[notes/'candidate-one.md',notes/'candidate-two.md'] if shape=='ambiguous' else [notes/'candidate-new\nline.md']
    for p in paths:p.write_text('---\ntitle: Example\nverified: []\n---\nBody\n')
    before={str(p):p.read_bytes() for p in paths};target=str(paths[0]) if shape=='newline-exact' else 'candidate'
    r=subprocess.run(['bash',str(E/'sb'),'verify',target],capture_output=True,text=True,timeout=10,env=dict(os.environ,SECOND_BRAIN_DIR=tmp,GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'"))
    if shape=='newline-exact':self.assertEqual(r.returncode,0,r.stderr);self.assertIn('human/lev',paths[0].read_text())
    else:
     self.assertEqual(r.returncode,2,r.stdout+r.stderr);self.assertEqual(r.stdout,'');self.assertIn('ambiguous or includes a newline',r.stderr);self.assertIn('exact note path',r.stderr);self.assertEqual({str(p):p.read_bytes() for p in paths},before);self.assertFalse((root/'.git/index').exists())
if __name__=='__main__':unittest.main()
