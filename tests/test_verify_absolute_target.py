"""Relative explicit note paths keep one identity after Git changes cwd."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyAbsoluteTargetTests(unittest.TestCase):
 def test_relative_note_commits_same_stamped_target_not_root_namesake(self):
  for mode in ('absent','collision','dotdot','literal','symlink'):
   with self.subTest(mode=mode),tempfile.TemporaryDirectory() as d:
    v=Path(d);n=v/'brain/notes';n.mkdir(parents=True);name='sample[1].md' if mode=='literal' else 'sample.md';p=n/name;p.write_text('---\nverified: []\n---\nBody\n');foreign=v/name
    if mode=='collision':foreign.write_text('Root namesake unchanged\n')
    if mode=='symlink':target=n/'target.md';p.rename(target);p.symlink_to('target.md')
    env=dict(os.environ,SECOND_BRAIN_DIR=d,GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
    def g(*a):return subprocess.check_output(['git','-C',d,*a],env=env)
    for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):g(*a)
    head=g('rev-parse','HEAD');arg='../notes/'+name if mode=='dotdot' else name;x=subprocess.run(['bash',str(SCRIPT),arg,'--by','human/test'],cwd=n,env=env,text=True,capture_output=True,timeout=3);self.assertEqual(x.returncode,0,x.stdout+x.stderr);self.assertIn('by: "human/test"',p.read_text())
    if mode=='symlink':self.assertTrue(p.is_symlink());self.assertEqual(g('rev-parse','HEAD'),head);self.assertIn(b' M brain/notes/target.md',g('status','--porcelain'))
    else:
     self.assertNotEqual(g('rev-parse','HEAD'),head);self.assertEqual(g('diff-tree','--no-commit-id','--name-only','-r','HEAD').decode().splitlines(),['brain/notes/'+name]);self.assertIn('by: "human/test"',g('show','HEAD:brain/notes/'+name).decode());self.assertEqual(g('status','--porcelain'),b'')
     if mode=='collision':self.assertEqual(foreign.read_text(),'Root namesake unchanged\n');self.assertEqual(g('show','HEAD:'+name),b'Root namesake unchanged\n')
if __name__=='__main__':unittest.main()
