"""A failed Markdown candidate read is an incomplete audit, not warning 1."""
from pathlib import Path
import os,subprocess,tempfile,unittest
E=Path(__file__).resolve().parents[1]/'execution'
class AuditReadErrorTests(unittest.TestCase):
 def test_directory_and_dangling_candidate_read_errors(self):
  for shape in ('directory','dangling'):
   with self.subTest(shape=shape),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)/'brain';root.mkdir();p=root/'bad.md'
    if shape=='directory':p.mkdir()
    else:p.symlink_to(root/'absent')
    x=subprocess.run(['bash',str(E/'audit-edges.sh'),str(root)],capture_output=True,text=True,timeout=5)
    self.assertEqual(x.returncode,2,x.stderr);self.assertEqual(x.stdout,'');self.assertIn('Edge audit incomplete:',x.stderr);self.assertIn('bad.md',x.stderr);self.assertNotIn('Traceback',x.stderr)
 def test_normal_and_policy_warning_unchanged(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)/'brain';root.mkdir();p=root/'a.md';p.write_text('---\ntitle: A\n---\nbody')
   for text,want in [(p.read_text(),0),('---\nlinks:\n  - target: missing\n    rel: nonsense\n---\nbody',1)]:
    p.write_text(text);before=p.read_bytes();x=subprocess.run(['bash',str(E/'audit-edges.sh'),str(root)],capture_output=True,text=True,timeout=5);self.assertEqual(x.returncode,want,x.stderr);self.assertEqual(x.stderr,'');self.assertEqual(p.read_bytes(),before)
if __name__=='__main__':unittest.main()
