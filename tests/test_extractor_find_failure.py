"""Directory discovery failures must not become successful partial extraction."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'

class ExtractorFindFailureTests(unittest.TestCase):
 def test_failed_find_partial_list_no_output_all_formats_and_cleanup(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);brain=root/'brain';brain.mkdir();p=brain/'a.md';p.write_text('[[target]]');bin=root/'bin';bin.mkdir();scratch=root/'tmp';scratch.mkdir()
   stub=bin/'find';stub.write_text('#!/bin/bash\nprintf "%s\\0" "$1/a.md"\necho synthetic-find-failure >&2\nexit 7\n');stub.chmod(0o755)
   env=dict(os.environ,PATH=str(bin)+os.pathsep+os.environ['PATH'],TMPDIR=str(scratch),SECOND_BRAIN_DIR=str(root))
   for fmt in ('simple','detailed','json','csv'):
    r=subprocess.run(['bash',str(E/'extract-wikilinks.sh'),str(brain),fmt],env=env,capture_output=True,text=True)
    self.assertEqual(r.returncode,2,r.stderr);self.assertEqual(r.stdout,'');self.assertIn('directory scan incomplete',r.stderr);self.assertEqual(list(scratch.iterdir()),[])
   for fmt in ('--summary','--json'):
    r=subprocess.run(['bash',str(E/'validate-wikilinks.sh'),fmt],env=env,capture_output=True,text=True)
    self.assertEqual(r.returncode,2,r.stderr);self.assertEqual(r.stdout,'');self.assertIn('validation incomplete',r.stderr);self.assertEqual(list(scratch.iterdir()),[])
   self.assertEqual(p.read_text(),'[[target]]')
 def test_valid_special_paths_empty_dir_and_file_mode(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);scratch=root/'tmp';scratch.mkdir();brain=root/'brain';brain.mkdir();env=dict(os.environ,TMPDIR=str(scratch))
   r=subprocess.run(['bash',str(E/'extract-wikilinks.sh'),str(brain),'csv'],env=env,capture_output=True,text=True);self.assertEqual(r.returncode,0);self.assertEqual(r.stdout,'file,line,target,alias,section,block\n')
   p=brain/'line\ncafé.md';p.write_text('[[target]]')
   for target in (p,brain):
    r=subprocess.run(['bash',str(E/'extract-wikilinks.sh'),str(target),'simple'],env=env,capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(r.stdout,'target\n')
   self.assertEqual(list(scratch.iterdir()),[])

if __name__=='__main__':unittest.main()
