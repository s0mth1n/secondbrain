"""Verification commit failures are not reported as successful commits."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyCommitErrorsTests(unittest.TestCase):
 def test_hook_diff_and_commit_failures_and_success(self):
  for mode in ('hook','diff','commit','success'):
   with self.subTest(mode=mode), tempfile.TemporaryDirectory() as d:
    v=Path(d)/'vault';n=v/'brain/notes';n.mkdir(parents=True);note=n/'sample.md';note.write_text('---\nverified: []\n---\nBody\n');env=dict(os.environ,SECOND_BRAIN_DIR=str(v));env.pop('GIT_CONFIG_PARAMETERS',None)
    def g(*a):return subprocess.check_output(['git','-C',str(v),*a],env=env)
    for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['config','core.hooksPath',str(v/'.git/hooks')],['add','.'],['commit','-qm','fixture']):g(*a)
    head=g('rev-parse','HEAD');mark=Path(d)/'commit-attempt'
    if mode=='hook':
     h=v/'.git/hooks/pre-commit';h.write_text('#!/bin/sh\nprintf "Synthetic hook refusal\\n" >&2\nexit 23\n');h.chmod(0o755)
    b=Path(d)/'bin';b.mkdir();stub=b/'git';stub.write_text('#!/bin/bash\ncase " $* " in\n *" diff --cached --quiet -- "*) [[ "$MODE" != diff ]] || exit 42;;\n *" commit "*) printf attempt > "$COMMIT_MARK"; if [[ "$MODE" == commit ]]; then printf "Synthetic commit refusal\\n" >&2; exit 45; fi;;\nesac\nexec '+shutil.which('git')+' "$@"\n');stub.chmod(0o755);env.update(PATH=str(b)+os.pathsep+env['PATH'],MODE=mode,COMMIT_MARK=str(mark))
    x=subprocess.run(['bash',str(SCRIPT),'sample','--by','human/test'],env=env,text=True,capture_output=True,timeout=5);self.assertIn('by: "human/test"',note.read_text());self.assertIn('Successfully stamped',x.stdout)
    if mode=='success':self.assertEqual(x.returncode,0,x.stderr);self.assertIn('Committed verification',x.stdout);self.assertNotEqual(g('rev-parse','HEAD'),head);self.assertEqual(g('status','--porcelain'),b'')
    else:
     self.assertEqual(x.returncode,42 if mode=='diff' else 45 if mode=='commit' else 1,x.stdout+x.stderr);self.assertNotIn('Committed verification',x.stdout);self.assertEqual(g('rev-parse','HEAD'),head);self.assertEqual(g('diff','--cached','--name-only').decode().splitlines(),['brain/notes/sample.md']);self.assertIn(b'by: "human/test"',g('show',':brain/notes/sample.md'));self.assertEqual(mark.exists(),mode!='diff');self.assertIn('selected-note inspection failed' if mode=='diff' else 'Git commit failed',x.stderr)
     if mode=='hook':self.assertIn('Synthetic hook refusal',x.stderr)
if __name__=='__main__':unittest.main()
