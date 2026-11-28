"""Runtime stderr is preserved, never parsed as indexed graph findings."""
from pathlib import Path
import os,shutil,subprocess,sys,tempfile,unittest
E=Path(__file__).resolve().parents[1]/'execution'
class CiIndexedStderrTests(unittest.TestCase):
 def test_selective_step10_streams_and_status(self):
  for status in (0,5,126):
   with self.subTest(status=status),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);(root/'brain').mkdir();(root/'context').mkdir();scripts=root/'execution';scripts.mkdir();scratch=root/'tmp';scratch.mkdir()
    shutil.copyfile(E/'ci-validate.sh',scripts/'ci-validate.sh')
    for name,body in {'validate-wikilinks.sh':'#!/bin/bash\nexit 0\n','audit-edges.sh':'#!/bin/bash\nexit 0\n','graph-health.py':'raise SystemExit(0)\n','conflicts.py':'raise SystemExit(0)\n'}.items():
     p=scripts/name;p.write_text(body);p.chmod(0o755)
    # Consume only stdin-based snippets, recognize step10 by its fixed marker.
    runtime=root/'python';runtime.write_text('#!/usr/bin/env python3\nimport sys,subprocess\nif sys.argv[1]=="-c":sys.exit(0)\nif sys.argv[1]=="-":\n s=sys.stdin.read()\n if "GRAPH_DB_MISSING" in s:\n  print("UNRESOLVED:9\\n  [UNRESOLVED GRAPH EDGE] stderr-only-fake",file=sys.stderr)\n  print("OK")\n  sys.exit('+str(status)+')\n sys.exit(subprocess.run(['+repr(sys.executable)+',*sys.argv[1:]],input=s,text=True).returncode)\nsys.exit(subprocess.run(['+repr(sys.executable)+',*sys.argv[1:]]).returncode)\n');runtime.chmod(0o755)
    subprocess.run(['git','init','-q',tmp],check=True,capture_output=True)
    r=subprocess.run(['bash',str(scripts/'ci-validate.sh')],env=dict(os.environ,SECOND_BRAIN_DIR=tmp,SB_PYTHON=str(runtime),SB_GRAPH_HEALTH_PY=str(runtime),TMPDIR=str(scratch)),capture_output=True,text=True,timeout=15)
    self.assertEqual(r.returncode,0 if status==0 else 2,r.stdout+r.stderr);self.assertIn('=== Summary ===',r.stdout);self.assertEqual(r.stderr,'UNRESOLVED:9\n  [UNRESOLVED GRAPH EDGE] stderr-only-fake\n');self.assertNotIn('stderr-only-fake',r.stdout);self.assertEqual(list(scratch.iterdir()),[])
    if status==0:self.assertIn('[OK] No unresolved graph edges',r.stdout);self.assertNotIn('incomplete',r.stdout)
    else:self.assertIn('Indexed graph integrity incomplete (exit '+str(status)+')',r.stdout)
if __name__=='__main__':unittest.main()
