"""Runtime stderr is preserved, never parsed as indexed graph findings."""
from pathlib import Path
import os,shutil,subprocess,sys,tempfile,unittest
E=Path(__file__).resolve().parents[1]/'execution'
class CiIndexedStreamErrorsTests(unittest.TestCase):
 def test_replay_and_allocation_failures(self):
  for status,sink,allocation in [(v,s,a) for v in (0,5) for s in ("normal","closed","full") for a in (False,True)]:
   with self.subTest(status=status,sink=sink,allocation=allocation),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);(root/'brain').mkdir();(root/'context').mkdir();scripts=root/'execution';scripts.mkdir();scratch=root/'tmp';scratch.mkdir()
    shutil.copyfile(E/'ci-validate.sh',scripts/'ci-validate.sh')
    for name,body in {'validate-wikilinks.sh':'#!/bin/bash\nexit 0\n','audit-edges.sh':'#!/bin/bash\nexit 0\n','graph-health.py':'raise SystemExit(0)\n','conflicts.py':'raise SystemExit(0)\n'}.items():
     p=scripts/name;p.write_text(body);p.chmod(0o755)
    # Consume only stdin-based snippets, recognize step10 by its fixed marker.
    runtime=root/'python';runtime.write_text('#!/usr/bin/env python3\nimport sys,subprocess\nif sys.argv[1]=="-c":sys.exit(0)\nif sys.argv[1]=="-":\n s=sys.stdin.read()\n if "GRAPH_DB_MISSING" in s:\n  print("UNRESOLVED:9\\n  [UNRESOLVED GRAPH EDGE] stderr-only-fake",file=sys.stderr)\n  print("OK")\n  sys.exit('+str(status)+')\n sys.exit(subprocess.run(['+repr(sys.executable)+',*sys.argv[1:]],input=s,text=True).returncode)\nsys.exit(subprocess.run(['+repr(sys.executable)+',*sys.argv[1:]]).returncode)\n');runtime.chmod(0o755)
    subprocess.run(['git','init','-q',tmp],check=True,capture_output=True)
    shim=root/'shim';shim.mkdir();counter=root/'mktemp-count'
    real=shutil.which('mktemp')
    (shim/'mktemp').write_text('#!/bin/bash\nn=$(cat '+str(counter)+' 2>/dev/null || echo 0)\nn=$((n+1))\necho "$n" > '+str(counter)+'\nif [[ "$n" == 3 ]]; then exit 1; fi\nexec '+real+' "$@"\n');(shim/'mktemp').chmod(0o755)
    env=dict(os.environ,SECOND_BRAIN_DIR=tmp,SB_PYTHON=str(runtime),SB_GRAPH_HEALTH_PY=str(runtime),TMPDIR=str(scratch))
    if allocation:env['PATH']=str(shim)+':'+env['PATH']
    redirect={'normal':'','closed':'2>&-','full':'2>/dev/full'}[sink]
    import shlex
    r=subprocess.run(['bash','-c','bash '+shlex.quote(str(scripts/'ci-validate.sh'))+' '+redirect],env=env,capture_output=True,text=True,timeout=15)
    want=2 if allocation or status or sink!='normal' else 0
    self.assertEqual(r.returncode,want,r.stdout+r.stderr);self.assertIn('=== Summary ===',r.stdout);self.assertEqual(list(scratch.iterdir()),[])
    self.assertNotIn('stderr-only-fake',r.stdout)
    if allocation:self.assertIn('cannot allocate stderr report',r.stdout)
    elif sink!='normal':self.assertIn('stderr replay incomplete',r.stdout)
    else:self.assertIn('stderr-only-fake',r.stderr)
if __name__=='__main__':unittest.main()
