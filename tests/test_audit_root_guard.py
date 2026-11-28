"""A missing or non-directory audit root is not a clean empty audit."""
from pathlib import Path
import os,subprocess,tempfile,unittest
E=Path(__file__).resolve().parents[1]/'execution'
class AuditRootGuardTests(unittest.TestCase):
 def run_audit(self,path):return subprocess.run(['bash',str(E/'audit-edges.sh'),str(path)],capture_output=True,text=True,timeout=5)
 def test_non_directories_refuse_before_clean_report(self):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp);f=r/'regular';f.write_text('unchanged');broken=r/'dangling';broken.symlink_to(r/'absent');fifo=r/'fifo';os.mkfifo(fifo)
   for p in [r/'absent',f,broken,fifo]:
    with self.subTest(path=p.name):
     x=self.run_audit(p);self.assertEqual(x.returncode,2);self.assertEqual(x.stdout,'');self.assertIn('Edge audit incomplete',x.stderr);self.assertNotIn('[OK]',x.stderr)
   self.assertEqual(f.read_text(),'unchanged')
 def test_empty_and_linked_directory_remain_valid(self):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp);d=r/'brain';d.mkdir();link=r/'brain-link';link.symlink_to(d,target_is_directory=True)
   for p in [d,link]:
    with self.subTest(path=p.name):
     x=self.run_audit(p);self.assertEqual(x.returncode,0,x.stderr);self.assertIn('Typed edges: 0',x.stdout);self.assertIn('[OK]',x.stdout);self.assertEqual(x.stderr,'')
if __name__=='__main__':unittest.main()
