"""Explicit resolver operational failure is not a verified broken link."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'

class ValidatorResolverFailureTests(unittest.TestCase):
 def run_case(self,mode,status,fmt):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);scripts=root/'scripts';scripts.mkdir();brain=root/'brain';brain.mkdir();scratch=root/'tmp';scratch.mkdir();note=brain/'a.md';note.write_text('[[target|Alias]]');before=note.read_bytes()
   for name in ('validate-wikilinks.sh','extract-wikilinks.sh'):
    shutil.copyfile(E/name,scripts/name);(scripts/name).chmod(0o755)
   resolver=scripts/'resolve-wikilink.sh'
   if status!='missing':
    resolver.write_text('#!/bin/bash\n'+('if [[ -e "${0}.called" ]]; then exit '+str(status)+'; fi\ntouch "${0}.called"\nexit 0\n' if mode=='alias' else 'exit '+str(status)+'\n'));resolver.chmod(0o755)
   r=subprocess.run(['bash',str(scripts/'validate-wikilinks.sh'),fmt],env=dict(os.environ,SECOND_BRAIN_DIR=str(root),TMPDIR=str(scratch)),capture_output=True,text=True,timeout=10)
   self.assertEqual(note.read_bytes(),before);self.assertEqual(list(scratch.iterdir()),[])
   return r
 def test_operational_failures_refuse_final_output(self):
  for mode in ('simple','alias'):
   for status in (3,7,126,127,'missing'):
    if mode=='alias' and status=='missing':continue
    for fmt in ('--summary','--json'):
     with self.subTest(mode=mode,status=status,fmt=fmt):
      r=self.run_case(mode,status,fmt);self.assertEqual(r.returncode,2,r.stderr);self.assertEqual(r.stdout,'');self.assertIn('resolution failed; validation incomplete',r.stderr);self.assertNotIn('Traceback',r.stderr)
 def test_absent_and_ambiguous_keep_findings_exit(self):
  for status in (1,2):
   r=self.run_case('simple',status,'--summary');self.assertEqual(r.returncode,1,r.stderr);self.assertIn('Broken links:      1',r.stdout)
   r=self.run_case('simple',status,'--json');self.assertEqual(r.returncode,0,r.stderr);self.assertIn('"target"',r.stdout)

if __name__=='__main__':unittest.main()
