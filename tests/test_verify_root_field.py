"""Verification replacement only targets the root field it detected."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyRootFieldTests(unittest.TestCase):
 def test_nested_verified_metadata_survives_root_replacement(self):
  for order in ('before','after','only','tab'):
   with self.subTest(order=order),tempfile.TemporaryDirectory() as d:
    v=Path(d);notes=v/'brain/notes';notes.mkdir(parents=True);note=notes/'sample.md';nested='metadata:\n  verified: nested-value\n  owner: preserved-owner\n';root='verified:\n  - by: human/old\n    at: old-time\n'
    if order=='tab':nested='metadata:\n\tverified: nested-value\n\towner: preserved-owner\n'
    fm=nested+root if order in ('before','tab') else root+nested if order=='after' else nested
    raw='---\n'+fm+'truth_state: current\n---\nBody\n';note.write_text(raw);env=dict(os.environ,SECOND_BRAIN_DIR=d,GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
    def g(*a):return subprocess.check_output(['git','-C',d,*a],env=env)
    for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):g(*a)
    x=subprocess.run(['bash',str(SCRIPT),'sample','--by','human/new'],env=env,text=True,capture_output=True,timeout=5);self.assertEqual(x.returncode,0,x.stdout+x.stderr);text=note.read_text();self.assertIn(nested,text);self.assertEqual(text.count('\nverified:\n'),1);self.assertIn('  - by: "human/new"\n',text);self.assertNotIn('human/old',text);self.assertIn('truth_state: current\n',text);self.assertTrue(text.endswith('---\nBody\n'));self.assertEqual(g('show','HEAD:brain/notes/sample.md').decode(),text);self.assertEqual(g('status','--porcelain'),b'')
if __name__=='__main__':unittest.main()
