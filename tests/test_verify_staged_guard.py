"""Verification does not consume an observed preexisting Git index."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyStagedGuardTests(unittest.TestCase):
 def fixture(self,mode):
  with tempfile.TemporaryDirectory() as d:
   v=Path(d)/'vault';notes=v/'brain/notes';notes.mkdir(parents=True);n=notes/'sample.md';original='---\nverified: []\n---\nBody\n';n.write_text(original);foreign=v/'foreign';foreign.write_text('old\n');env=dict(os.environ,SECOND_BRAIN_DIR=str(v),GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
   def g(*a):return subprocess.check_output(['git','-C',str(v),*a],env=env)
   repo=mode!='nonrepo'
   if repo:
    for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):g(*a)
    head=g('rev-parse','HEAD')
    if mode=='foreign':foreign.write_text('staged\n');g('add','foreign');foreign.write_text('unstaged\n')
    if mode=='same':n.write_text(original+'staged body\n');g('add','brain/notes/sample.md');n.write_text(original+'unstaged body\n')
    stage=g('ls-files','--stage');note_before=n.read_text();foreign_before=foreign.read_text()
   if mode in ('entryerror','posterror','poststaged','entrythenstaged','latestaged'):
    b=Path(d)/'bin';b.mkdir();count=Path(d)/'count';stub=b/'git';stub.write_text('#!/bin/bash\ncase " $* " in\n *" diff --cached --quiet "*)\n c=0; [[ ! -f "$COUNT_FILE" ]] || c=$(cat "$COUNT_FILE"); c=$((c+1)); printf "%s" "$c" > "$COUNT_FILE"\n if [[ "$MODE:$c" == latestaged:2 ]]; then printf latestaged > "$VAULT_UNDER_TEST/foreign"; '+shutil.which('git')+' -C "$VAULT_UNDER_TEST" add foreign; fi\n case "$MODE:$c" in entryerror:1|posterror:2|entrythenstaged:1) exit 42;; poststaged:2|entrythenstaged:2) exit 1;; esac\n ;;\nesac\nexec '+shutil.which('git')+' "$@"\n');stub.chmod(0o755);env.update(PATH=str(b)+os.pathsep+env['PATH'],COUNT_FILE=str(count),MODE=mode,VAULT_UNDER_TEST=str(v))
   x=subprocess.run(['bash',str(SCRIPT),'sample','--by','human/test'],env=env,text=True,capture_output=True,timeout=5)
   self.assertIn('by: "human/test"',n.read_text());self.assertIn('Successfully stamped',x.stdout)
   if mode=='clean':
    self.assertEqual(x.returncode,0,x.stderr);self.assertNotEqual(g('rev-parse','HEAD'),head);self.assertEqual(g('diff-tree','--no-commit-id','--name-only','-r','HEAD').decode().splitlines(),['brain/notes/sample.md']);self.assertIn(b'by: "human/test"',g('show','HEAD:brain/notes/sample.md'));self.assertEqual(g('status','--porcelain'),b'')
   else:
    error=mode in ('nonrepo','entryerror','posterror','entrythenstaged');self.assertEqual(x.returncode,128 if mode=='nonrepo' else 42 if error else 0,x.stdout+x.stderr);self.assertIn('inspection failed' if error else 'auto-commit deferred',x.stderr);self.assertNotIn('Committed verification',x.stdout)
    if repo:
     self.assertEqual(g('rev-parse','HEAD'),head)
     if mode=='latestaged':self.assertEqual(g('diff','--cached','--name-only').decode().splitlines(),['foreign']);self.assertEqual(g('show',':foreign'),b'latestaged')
     else:self.assertEqual(g('ls-files','--stage'),stage);self.assertEqual(foreign.read_text(),foreign_before)
    if mode=='same':self.assertIn('unstaged body',n.read_text())
 def test_staged_and_clean_and_observation_errors(self):
  for mode in ('foreign','same','clean','nonrepo','entryerror','posterror','poststaged','entrythenstaged','latestaged'):
   with self.subTest(mode=mode):self.fixture(mode)
if __name__=='__main__':unittest.main()
