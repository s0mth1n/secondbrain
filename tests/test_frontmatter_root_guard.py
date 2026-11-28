"""A missing frontmatter scan root is incomplete, not an empty success."""
from pathlib import Path
import tempfile,subprocess,os,unittest
D=Path(__file__).resolve().parents[1]/'execution/fix-frontmatter.sh'
class FrontmatterRootGuardTests(unittest.TestCase):
 def test_missing_and_dangling_roots_fail_before_summary_or_mutation(self):
  for dangling in (False,True):
   for dry in (False,True):
    with self.subTest(dangling=dangling,dry=dry),tempfile.TemporaryDirectory() as tmp:
     r=Path(tmp);p=r/'root';sentinel=r/'other.md';sentinel.write_text('Keep\n')
     if dangling:p.symlink_to(r/'missing')
     x=subprocess.run(['bash',str(D),str(p),*(['--dry-run'] if dry else [])],capture_output=True,text=True,timeout=5);self.assertEqual(x.returncode,2,x.stderr);self.assertEqual(x.stdout,'');self.assertIn('root does not exist',x.stderr);self.assertEqual(sentinel.read_text(),'Keep\n');self.assertEqual(p.is_symlink(),dangling);self.assertFalse(p.exists())
 def test_file_directory_empty_and_symlink_controls(self):
  for shape in ('file','directory','empty','symlink-file','symlink-directory'):
   for dry in (False,True):
    with self.subTest(shape=shape,dry=dry),tempfile.TemporaryDirectory() as tmp:
     r=Path(tmp);folder=r/'real';folder.mkdir();note=folder/'note.md'
     if shape!='empty':note.write_text('Body\n')
     target=note if shape.endswith('file') else folder
     if shape.startswith('symlink'):
      root=r/('root.md' if shape.endswith('file') else 'root');root.symlink_to(target,target_is_directory=shape.endswith('directory'))
     else:root=target
     before=note.read_bytes() if note.exists() else None
     x=subprocess.run(['bash',str(D),str(root),*(['--dry-run'] if dry else [])],capture_output=True,text=True,timeout=5);self.assertEqual(x.returncode,0,x.stderr)
     # find's default physical traversal does not follow explicit symlink roots.
     changed=not dry and shape in ('file','directory')
     if changed:self.assertTrue(note.read_text().startswith('---\n'));self.assertTrue(note.read_text().endswith('Body\n'));self.assertIn('1 fixed',x.stdout)
     elif before is not None:self.assertEqual(note.read_bytes(),before)
     else:self.assertFalse(note.exists())
     if shape.startswith('symlink'):self.assertTrue(root.is_symlink())
if __name__=='__main__':unittest.main()
