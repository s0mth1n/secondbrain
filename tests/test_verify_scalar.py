"""Verification writer encodes by values as literal YAML strings."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
import yaml
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyScalarTests(unittest.TestCase):
 def test_verifier_literal_identity_and_list_integration(self):
  for value in ('human/test','human: reviewer','human/test # team','true','[human/test]','null','007','quote"slash\\name','', 'अनिकेत'):
   with self.subTest(value=value),tempfile.TemporaryDirectory() as d:
    n=Path(d)/'brain/notes';n.mkdir(parents=True);p=n/'sample.md';p.write_text('---\nverified: []\ntruth_state: current\n---\nBody\n');e=dict(os.environ,SECOND_BRAIN_DIR=d,GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
    def g(*a):return subprocess.check_output(['git','-C',d,*a],env=e)
    for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):g(*a)
    x=subprocess.run(['bash',str(SCRIPT),'sample','--by',value],env=e,text=True,capture_output=True,timeout=3);self.assertEqual(x.returncode,0,x.stdout+x.stderr);text=p.read_text();fm=yaml.safe_load(text.split('---\n')[1]);actual=fm['verified'][0]['by'];self.assertIsInstance(actual,str);self.assertEqual(actual,value or 'human/lev');self.assertEqual(fm['truth_state'],'current');self.assertTrue(text.endswith('---\nBody\n'));self.assertEqual(g('show','HEAD:brain/notes/sample.md').decode(),text)
    y=subprocess.run(['bash',str(SCRIPT),'--list'],env=e,text=True,capture_output=True,timeout=3);self.assertEqual(y.returncode,0,y.stderr);self.assertNotIn('sample.md',y.stdout)
if __name__=='__main__':unittest.main()
