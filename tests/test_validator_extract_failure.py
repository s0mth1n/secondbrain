"""Explicit extractor failures must not become a successful empty audit."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'

class ValidatorExtractFailureTests(unittest.TestCase):
 def run_case(self,phase,fmt,partial=False):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);scripts=root/'scripts';scripts.mkdir();brain=root/'brain';brain.mkdir();scratch=root/'tmp';scratch.mkdir()
   p=brain/'a.md';p.write_text('Body');before=p.read_bytes()
   shutil.copyfile(E/'validate-wikilinks.sh',scripts/'validate-wikilinks.sh')
   if phase!='missing':
    stub=scripts/'extract-wikilinks.sh';stub.write_text('#!/bin/bash\nif [[ "$2" == '+phase+' ]]; then\n'+('echo partial-target\n' if partial else '')+'echo synthetic-extractor-failure >&2\nexit 7\nfi\nexit 0\n');stub.chmod(0o755)
   r=subprocess.run(['bash',str(scripts/'validate-wikilinks.sh'),fmt],env=dict(os.environ,SECOND_BRAIN_DIR=str(root),TMPDIR=str(scratch)),capture_output=True,text=True,timeout=10)
   self.assertEqual(p.read_bytes(),before);self.assertEqual(list(scratch.iterdir()),[])
   return r
 def test_simple_failure_partial_output_and_missing_extractor(self):
  for phase,partial in [('simple',False),('simple',True),('missing',False)]:
   for fmt in ('--summary','--json'):
    with self.subTest(phase=phase,partial=partial,fmt=fmt):
     r=self.run_case(phase,fmt,partial);self.assertEqual(r.returncode,2,r.stderr);self.assertEqual(r.stdout,'');self.assertIn('validation incomplete',r.stderr);self.assertNotIn('[OK]',r.stdout)
 def test_detailed_failure_not_silently_ignored(self):
  for fmt in ('--summary','--json'):
   r=self.run_case('detailed',fmt,True);self.assertEqual(r.returncode,2,r.stderr);self.assertEqual(r.stdout,'');self.assertIn('detail extraction failed',r.stderr);self.assertNotIn('Traceback',r.stderr)

if __name__=='__main__':unittest.main()
