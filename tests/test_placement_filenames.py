"""Placement checks classify actual Git filenames, not quoted display names."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'

class PlacementFilenameTests(unittest.TestCase):
 def git(self,root,*args):return subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True)
 def check(self,root,*args,skip='0'):
  return subprocess.run(['bash',str(E/'check-placement.sh'),*args],env=dict(os.environ,SECOND_BRAIN_DIR=str(root),SKIP_PLACEMENT_CHECK=skip),capture_output=True,text=True)
 def test_allowed_special_paths_both_modes(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);self.git(root,'init','-q');(root/'brain/notes').mkdir(parents=True)
   for name in ('café.md','quote".md','tab\tname.md','line\nname.md','back\\slash.md','space name.md'):(root/'brain/notes'/name).write_text('Body')
   self.git(root,'add','.');before=self.git(root,'ls-files','--stage','-z').stdout
   for args in ((),('--all',)):
    r=self.check(root,*args);self.assertEqual(r.returncode,0,r.stderr);self.assertIn('(6 new markdown file(s) checked)',r.stdout)
   self.assertEqual(self.git(root,'ls-files','--stage','-z').stdout,before)
 def test_forbidden_special_paths_and_bypass(self):
  for name in ('café.md','line\nname.md','quote".md'):
   with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);self.git(root,'init','-q');(root/name).write_text('Body');self.git(root,'add','.')
    for args in ((),('--all',)):
     r=self.check(root,*args);self.assertEqual(r.returncode,1,r.stdout+r.stderr);self.assertIn('[FAIL]',r.stderr)
    r=self.check(root,skip='1');self.assertEqual(r.returncode,0);self.assertIn('[WARN]',r.stderr)
 def test_git_failure_not_reported_success_and_temp_cleaned(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);scratch=root/'scratch';scratch.mkdir()
   r=subprocess.run(['bash',str(E/'check-placement.sh')],env=dict(os.environ,SECOND_BRAIN_DIR=tmp,TMPDIR=str(scratch)),capture_output=True,text=True)
   self.assertNotEqual(r.returncode,0);self.assertNotIn('[OK]',r.stdout);self.assertEqual(list(scratch.iterdir()),[])

if __name__=='__main__':unittest.main()
