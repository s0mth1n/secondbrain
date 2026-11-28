"""Overlapping CI audits retain their own reports and clean owned temp files."""
from pathlib import Path
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'

class CiAuditTempTests(unittest.TestCase):
 def test_overlapping_reports_no_cross_talk_and_cleanup(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);scratch=root/'tmp';scratch.mkdir();scripts=root/'execution';scripts.mkdir();gate=root/'gate';gate.mkdir()
   shutil.copyfile(E/'ci-validate.sh',scripts/'ci-validate.sh')
   files={'validate-wikilinks.sh':'#!/bin/bash\nexit 0\n','audit-edges.sh':'#!/bin/bash\necho "audit-$RUN_LABEL"\ntouch "$GATE/$RUN_LABEL"\nfor i in {1..200}; do [[ -e "$GATE/A" && -e "$GATE/B" ]] && break; sleep .01; done\nexit 1\n','conflicts.py':'raise SystemExit(0)\n','graph-health.py':'raise SystemExit(0)\n'}
   for name,body in files.items():p=scripts/name;p.write_text(body);p.chmod(0o755)
   runtime=root/'python';runtime.write_text('#!/bin/bash\nif [[ "$1" == -c ]]; then exit 0; fi\nexec '+sys.executable+' "$@"\n');runtime.chmod(0o755)
   jobs=[]
   for label in ('A','B'):
    vault=root/label;vault.mkdir();(vault/'brain').mkdir();(vault/'context').mkdir();(vault/'.secondbrain').mkdir()
    with sqlite3.connect(vault/'.secondbrain/vault.fts5.db') as db:db.executescript('CREATE TABLE nodes(path TEXT); CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
    subprocess.run(['git','init','-q',str(vault)],check=True,capture_output=True)
    env=dict(os.environ,SECOND_BRAIN_DIR=str(vault),SB_PYTHON=str(runtime),SB_GRAPH_HEALTH_PY=str(runtime),TMPDIR=str(scratch),RUN_LABEL=label,GATE=str(gate))
    jobs.append((label,subprocess.Popen(['bash',str(scripts/'ci-validate.sh')],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)))
   for label,p in jobs:
    out,err=p.communicate(timeout=15);self.assertEqual(p.returncode,1,out+err);self.assertIn('audit-'+label,out);self.assertNotIn('audit-'+('B' if label=='A' else 'A'),out);self.assertEqual(err,'')
   self.assertEqual(list(scratch.iterdir()),[])
 def test_no_fixed_report_path_and_exit_cleanup_installed(self):
  source=(E/'ci-validate.sh').read_text();self.assertNotIn('/tmp/audit_edges_out.txt',source);self.assertIn('trap cleanup_ci_reports EXIT',source)

if __name__=='__main__':unittest.main()
