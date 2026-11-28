"""Verifier YAML serialization preserves accepted nonprintable identities."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
import yaml
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyYamlPrintableTests(unittest.TestCase):
 def test_yaml_disallowed_literal_codepoints_are_escaped_without_astral_loss(self):
  values=['a'+chr(c)+'b' for c in range(0x80,0xa0) if c!=0x85]+['a\ufffeb','a\uffffb','😀 emoji','𐀀','a\ufdd0b',r'literal\u0080','quote"slash\\name','日本語']
  for value in values:
   with self.subTest(value=repr(value)),tempfile.TemporaryDirectory() as d:
    n=Path(d)/'brain/notes';n.mkdir(parents=True);p=n/'sample.md';p.write_text('---\nverified: []\ntruth_state: current\n---\nUncommitted body\n');e=dict(os.environ,SECOND_BRAIN_DIR=d,GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
    for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):subprocess.run(['git','-C',d,*a],env=e,check=True,capture_output=True)
    x=subprocess.run(['bash',str(SCRIPT),'sample','--by',value],env=e,capture_output=True,timeout=3);self.assertEqual(x.returncode,0,x.stdout+x.stderr);raw=p.read_text();parsed=yaml.safe_load(raw.split('---\n')[1]);self.assertEqual(parsed['verified'][0]['by'],value);self.assertIsInstance(parsed['verified'][0]['by'],str);self.assertEqual(parsed['truth_state'],'current');self.assertTrue(raw.endswith('---\nUncommitted body\n'));self.assertEqual(subprocess.check_output(['git','-C',d,'show','HEAD:brain/notes/sample.md'],env=e).decode(),raw)
    for c in value:
     if 0x80<=ord(c)<=0x9f or ord(c) in (0xfffe,0xffff):self.assertNotIn(c,raw);self.assertIn('\\u'+format(ord(c),'04x'),raw)
    y=subprocess.run(['bash',str(SCRIPT),'--list'],env=e,text=True,capture_output=True,timeout=3);self.assertEqual(y.returncode,0,y.stderr);self.assertNotIn('sample.md',y.stdout)
if __name__=='__main__':unittest.main()
