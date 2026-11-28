"""Resolver delegates literal option-looking note names to Python lookup."""
from pathlib import Path
import os,subprocess,tempfile,unittest
SCRIPT=Path(__file__).resolve().parents[1]/'execution/resolve-wikilink.sh'
class ResolverDashLiteralTests(unittest.TestCase):
 def test_present_absent_and_ambiguous_literal_targets(self):
  targets=['-n','-ne','-e','-E','-nE','-en','-x','--','--help','--version','-','ordinary','space target','café']
  for target in targets:
   with self.subTest(target=target),tempfile.TemporaryDirectory() as d:
    b=Path(d)/'brain';b.mkdir();e=dict(os.environ,SECOND_BRAIN_DIR=d)
    def run(t):return subprocess.run(['bash',str(SCRIPT),t,str(b)],env=e,capture_output=True,text=True,timeout=3)
    x=run(target);self.assertEqual(x.returncode,1,x.stderr);self.assertEqual(x.stdout,'')
    p=b/(target+'.md');p.write_text('# Synthetic\n');raw=p.read_bytes()
    for t in [target,target+'.md']:
     x=run(t);self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(x.stdout,str(p)+'\n');self.assertEqual(x.stderr,'')
    p.unlink();(b/'one').mkdir();(b/'two').mkdir()
    for folder in ['one','two']:(b/folder/(target+'.md')).write_bytes(raw)
    x=run(target);self.assertEqual(x.returncode,2,x.stderr);self.assertIn('Ambiguous target',x.stderr);self.assertEqual(x.stdout,'');x=run('one/'+target);self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(x.stdout,str(b/'one'/(target+'.md'))+'\n')
if __name__=='__main__':unittest.main()
