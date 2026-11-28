"""Verifier identifiers must not change physical/YAML line framing."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyFramingTests(unittest.TestCase):
 def test_controls_refused_and_ordinary_verifier_preserved(self):
  for value in ('human/test\ntruth_state: superseded','human/test\rhidden','human/\ttest','human/\x01test','human/\x7ftest','human/\x85test','human/\u2028test','human/\u2029test','human/test'):
   with self.subTest(value=repr(value)),tempfile.TemporaryDirectory() as d:
    v=Path(d);notes=v/'brain/notes';notes.mkdir(parents=True);note=notes/'sample.md';raw='---\nverified: []\ntruth_state: current\n---\nBody\n';note.write_text(raw);env=dict(os.environ,SECOND_BRAIN_DIR=d,GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
    def g(*a):return subprocess.check_output(['git','-C',d,*a],env=env)
    for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):g(*a)
    head=g('rev-parse','HEAD');stage=g('ls-files','--stage');x=subprocess.run(['bash',str(SCRIPT),'sample','--by',value],env=env,text=True,capture_output=True,timeout=5)
    if value=='human/test':self.assertEqual(x.returncode,0,x.stderr);self.assertIn('  - by: "human/test"\n',note.read_text());self.assertNotEqual(g('rev-parse','HEAD'),head)
    else:self.assertEqual(x.returncode,2,x.stdout+x.stderr);self.assertIn('Verifier contains unsupported',x.stderr);self.assertEqual(x.stdout,'');self.assertEqual(note.read_text(),raw);self.assertEqual(g('rev-parse','HEAD'),head);self.assertEqual(g('ls-files','--stage'),stage);self.assertEqual(g('status','--porcelain'),b'')
if __name__=='__main__':unittest.main()
