"""Whitespace-only verifier identities are refused without stamping."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
import yaml
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyBlankIdentityTests(unittest.TestCase):
 def test_blank_refusals_meaningful_spaces_and_default_compatibility(self):
  for value in ('   ','\u00a0','\u2003\u3000',' \u00a0 ',' human/test ','\u200b','',None):
   with self.subTest(value=repr(value)),tempfile.TemporaryDirectory() as d:
    n=Path(d)/'brain/notes';n.mkdir(parents=True);p=n/'sample.md';p.write_text('---\nverified: []\n---\nOnly uncommitted private body\n');e=dict(os.environ,SECOND_BRAIN_DIR=d,GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
    def g(*a):return subprocess.check_output(['git','-C',d,*a],env=e)
    for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid']):g(*a)
    (Path(d)/'sentinel').write_text('base\n');g('add','sentinel');g('commit','-qm','fixture');head=g('rev-parse','HEAD');stage=g('ls-files','--stage');status=g('status','--porcelain');before=p.read_bytes();ino=p.stat().st_ino
    args=['bash',str(SCRIPT),'sample']+([] if value is None else ['--by',value]);x=subprocess.run(args,env=e,capture_output=True,timeout=3)
    if value and not value.strip():self.assertEqual(x.returncode,2,x.stdout+x.stderr);self.assertIn(b'Verifier must contain a non-whitespace character',x.stderr);self.assertEqual(x.stdout,b'');self.assertEqual(p.read_bytes(),before);self.assertEqual(p.stat().st_ino,ino);self.assertEqual(g('rev-parse','HEAD'),head);self.assertEqual(g('ls-files','--stage'),stage);self.assertEqual(g('status','--porcelain'),status)
    else:self.assertEqual(x.returncode,0,x.stdout+x.stderr);self.assertEqual(yaml.safe_load(p.read_text().split('---\n')[1])['verified'][0]['by'],value or 'human/lev');self.assertIn('Only uncommitted private body',p.read_text());self.assertNotEqual(g('rev-parse','HEAD'),head)
if __name__=='__main__':unittest.main()
