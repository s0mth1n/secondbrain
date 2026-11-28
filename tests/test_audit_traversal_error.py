"""Edge traversal fails visibly on unreadable directories without following links."""
from pathlib import Path
import os,subprocess,tempfile,unittest
E=Path(__file__).resolve().parents[1]/'execution'
class AuditTraversalErrorTests(unittest.TestCase):
 @unittest.skipIf(os.geteuid()==0,'requires nonroot directory permission enforcement')
 def test_unreadable_brain_and_target_catalog_subtrees(self):
  for scope in ('brain','context'):
   with self.subTest(scope=scope),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);brain=root/'brain';brain.mkdir();parent=brain if scope=='brain' else root/'context';parent.mkdir(exist_ok=True);blocked=parent/'blocked';blocked.mkdir();(blocked/'bad.md').write_text('---\nlinks:\n  - target: absent\n---\n');blocked.chmod(0)
    try:x=subprocess.run(['bash',str(E/'audit-edges.sh'),str(brain)],capture_output=True,text=True,timeout=5)
    finally:blocked.chmod(0o700)
    self.assertEqual(x.returncode,2,x.stdout+x.stderr);self.assertEqual(x.stdout,'');self.assertIn('Edge audit incomplete: cannot scan',x.stderr);self.assertIn('blocked',x.stderr);self.assertNotIn('Traceback',x.stderr)
 def test_directory_symlinks_not_followed_and_md_directory_still_read_error(self):
  with tempfile.TemporaryDirectory() as tmp,tempfile.TemporaryDirectory() as outside:
   root=Path(tmp);brain=root/'brain';brain.mkdir();(Path(outside)/'bad.md').write_text('---\nlinks:\n  - target: missing\n---\n');(brain/'external').symlink_to(outside,target_is_directory=True)
   x=subprocess.run(['bash',str(E/'audit-edges.sh'),str(brain)],capture_output=True,text=True,timeout=5);self.assertEqual(x.returncode,0,x.stderr);self.assertIn('Typed edges: 0',x.stdout)
   (brain/'folder.md').mkdir();x=subprocess.run(['bash',str(E/'audit-edges.sh'),str(brain)],capture_output=True,text=True,timeout=5);self.assertEqual(x.returncode,2);self.assertIn('non-regular Markdown source',x.stderr)
if __name__=='__main__':unittest.main()
