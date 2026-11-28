"""Missing or nonregular merge inputs must not become clean empty output."""
from pathlib import Path
import tempfile,subprocess,os,unittest,sys
DRIVER=Path(__file__).resolve().parents[1]/'execution/merge-driver-frontmatter.sh'
class MergeInputGuardTests(unittest.TestCase):
 def run_case(self,kind,position,existing=True):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp);inputs=[r/n for n in ('base','ours','theirs')];out=r/'output'
   for p in inputs:p.write_text('Plain body\n')
   p=inputs[position];p.unlink()
   if kind=='directory':p.mkdir()
   elif kind=='fifo':os.mkfifo(p)
   elif kind=='dangling':p.symlink_to(r/'missing-target')
   elif kind=='symlink':(r/'real').write_text('Plain body\n');p.symlink_to(r/'real')
   elif kind=='empty':p.touch()
   elif kind=='unreadable':p.write_text('Plain body\n');p.chmod(0)
   if existing:out.write_text('Do not replace\n')
   x=subprocess.run(['bash',str(DRIVER),*map(str,inputs),str(out)],env=dict(os.environ,HOME=tmp,SB_MERGE_PYTHON=sys.executable),capture_output=True,text=True,timeout=5)
   if kind not in ('symlink','empty'):
    self.assertEqual(x.returncode,2,x.stderr);self.assertEqual(x.stdout,'');self.assertIn('not a readable regular file',x.stderr);self.assertIn(str(p),x.stderr);self.assertFalse((r/'.secondbrain').exists())
    if existing:self.assertEqual(out.read_text(),'Do not replace\n')
    else:self.assertFalse(out.exists())
   else:self.assertEqual(x.returncode,0,x.stderr);self.assertTrue(out.exists())
 def test_missing_directory_dangling_and_fifo_refuse_each_input(self):
  for kind in ('missing','directory','dangling','fifo','unreadable'):
   for pos in range(3):
    for existing in (True,False):
     with self.subTest(kind=kind,position=pos,existing=existing):self.run_case(kind,pos,existing)
 def test_regular_symlink_and_empty_regular_files_remain_accepted(self):
  for kind in ('symlink','empty'):
   for pos in range(3):
    with self.subTest(kind=kind,position=pos):self.run_case(kind,pos)
if __name__=='__main__':unittest.main()
