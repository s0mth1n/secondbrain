"""Missing --by operand cannot silently stamp the default identity."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
import yaml
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyByOperandTests(unittest.TestCase):
 def test_missing_operand_refusal_and_legacy_defaults(self):
  cases=[(['sample','--by'],False),(['--by'],False),(['sample'],True),(['sample','--by',''],True),(['--by','human/test','sample'],True),(['sample','--by','human/test'],True)]
  for args,ok in cases:
   with self.subTest(args=args),tempfile.TemporaryDirectory() as d:
    n=Path(d)/'brain/notes';n.mkdir(parents=True);p=n/'sample.md';raw='---\nverified: []\n---\nOnly uncommitted body\n';p.write_text(raw);e=dict(os.environ,SECOND_BRAIN_DIR=d,GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
    def g(*a):return subprocess.check_output(['git','-C',d,*a],env=e)
    for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid']):g(*a)
    (Path(d)/'sentinel').write_text('base\n');g('add','sentinel');g('commit','-qm','fixture');head=g('rev-parse','HEAD');stage=g('ls-files','--stage');status=g('status','--porcelain');ino=p.stat().st_ino
    x=subprocess.run(['bash',str(SCRIPT),*args],env=e,capture_output=True,timeout=3)
    if ok:self.assertEqual(x.returncode,0,x.stdout+x.stderr);self.assertEqual(yaml.safe_load(p.read_text().split('---\n')[1])['verified'][0]['by'],'human/test' if 'human/test' in args else 'human/lev');self.assertIn('Only uncommitted body',p.read_text());self.assertNotEqual(g('rev-parse','HEAD'),head)
    else:self.assertEqual(x.returncode,2,x.stdout+x.stderr);self.assertIn(b'--by requires a verifier argument',x.stderr);self.assertEqual(x.stdout,b'');self.assertEqual(p.read_text(),raw);self.assertEqual(p.stat().st_ino,ino);self.assertEqual(g('rev-parse','HEAD'),head);self.assertEqual(g('ls-files','--stage'),stage);self.assertEqual(g('status','--porcelain'),status)
if __name__=='__main__':unittest.main()
