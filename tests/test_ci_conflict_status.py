"""CI keeps wikilink findings advisory but operational failures are errors."""
from pathlib import Path
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'

class CiConflictStatusTests(unittest.TestCase):
 def run_fixture(self,status):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'brain').mkdir();(root/'context').mkdir();scripts=root/'execution';scripts.mkdir();scratch=root/'tmp';scratch.mkdir()
   shutil.copyfile(E/'ci-validate.sh',scripts/'ci-validate.sh')
   files={'validate-wikilinks.sh':'#!/bin/bash\nexit 0\n','audit-edges.sh':'#!/bin/bash\nexit 0\n','graph-health.py':'raise SystemExit(0)\n'}
   if status!='missing':files['conflicts.py']='print("synthetic-conflict-report")\nraise SystemExit('+str(status)+')\n'
   for name,body in files.items():p=scripts/name;p.write_text(body);p.chmod(0o755)
   # Isolate graph dependency, without pretending to test graph-health here.
   runtime=root/'python';runtime.write_text('#!/bin/bash\nif [[ "$1" == -c ]]; then exit 0; fi\nexec '+sys.executable+' "$@"\n');runtime.chmod(0o755)
   (root/'.secondbrain').mkdir()
   with sqlite3.connect(root/'.secondbrain/vault.fts5.db') as db:db.executescript('CREATE TABLE nodes(path TEXT); CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
   subprocess.run(['git','init','-q',tmp],check=True,capture_output=True)
   before={str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file() and '.git' not in p.parts}
   r=subprocess.run(['bash',str(scripts/'ci-validate.sh')],env=dict(os.environ,SECOND_BRAIN_DIR=tmp,SB_PYTHON=str(runtime),SB_GRAPH_HEALTH_PY=str(runtime),TMPDIR=str(scratch)),capture_output=True,text=True,timeout=15)
   self.assertEqual({str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file() and '.git' not in p.parts},before)
   self.assertEqual(list(scratch.iterdir()),[])
   return r
 def test_status_classes_and_remaining_checks(self):
  for status,want in [(0,0),(1,1),(2,2),(3,2),(7,2),(126,2),(127,2),('missing',2)]:
   with self.subTest(status=status):
    r=self.run_fixture(status);self.assertEqual(r.returncode,want,r.stdout+r.stderr)
    self.assertIn('10. Indexed Graph Integrity...',r.stdout)
    if want==2:
     self.assertIn('[FAIL] Errors detected',r.stdout)
     if status not in (2,'missing'):self.assertIn('Truth-state and conflict audit incomplete',r.stdout)
    elif want==1:self.assertIn('[WARN] Passed with warnings',r.stdout)
    else:self.assertIn('[PASS] All checks passed',r.stdout)

if __name__=='__main__':unittest.main()
