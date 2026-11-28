"""A missing/unsupported final scan source is not a clean wikilink audit."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'

class ValidatorScanPathTests(unittest.TestCase):
 def run_script(self,root,*args):
  return subprocess.run(['bash',str(E/'validate-wikilinks.sh'),*map(str,args)],env=dict(os.environ,SECOND_BRAIN_DIR=str(root)),capture_output=True,text=True,timeout=10)
 def test_missing_default_both_formats_no_temporary_files(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   for args in ((),('--summary',),('--json',)):
    r=self.run_script(root,*args);self.assertEqual(r.returncode,2,r.stderr);self.assertEqual(r.stdout,'');self.assertIn('not a file or directory',r.stderr);self.assertNotIn('Checking',r.stderr)
   self.assertEqual(list(root.iterdir()),[])
 def test_explicit_missing_keeps_existing_diagnostic(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);missing=root/'missing'
   r=self.run_script(root,missing);self.assertEqual(r.returncode,2);self.assertIn('Scan path does not exist:',r.stderr);self.assertEqual(r.stdout,'')
 @unittest.skipUnless(hasattr(os,'mkfifo'),'POSIX FIFO required')
 def test_fifo_scan_rejected_without_opening(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);fifo=root/'brain';os.mkfifo(fifo)
   for args in ((),(fifo,)):
    r=self.run_script(root,*args);self.assertEqual(r.returncode,2,r.stderr);self.assertIn('not a file or directory',r.stderr);self.assertEqual(r.stdout,'')
 def test_empty_default_and_explicit_file_override_still_work(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);brain=root/'brain';brain.mkdir()
   r=self.run_script(root);self.assertEqual(r.returncode,0,r.stderr);self.assertIn('[OK]',r.stdout)
   brain.rmdir();note=root/'note.md';note.write_text('No links')
   r=self.run_script(root,note);self.assertEqual(r.returncode,0,r.stderr);self.assertIn('[OK]',r.stdout);self.assertEqual(note.read_text(),'No links')

if __name__=='__main__':unittest.main()
