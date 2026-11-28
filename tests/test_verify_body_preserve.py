"""Verification metadata must not trim the Markdown body."""
from pathlib import Path
import os,subprocess,tempfile,unittest,yaml
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyBodyPreserveTests(unittest.TestCase):
 def test_exact_decoded_body_preserved(self):
  bodies=['\n    indented code\n\nlast line  \n\n','    only indented code','\n\tcode\t\n','   \n\t\n','','ordinary body\n','no final newline','\n# Heading\n\nparagraph\u00a0  \n']
  for body in bodies:
   with self.subTest(body=repr(body)),tempfile.TemporaryDirectory() as d:
    p=Path(d)/'brain/notes/sample.md';p.parent.mkdir(parents=True);p.write_text('---\nverified: []\ntitle: Body\n---\n'+body);e={k:v for k,v in os.environ.items() if not k.startswith('GIT_CONFIG')};e['SECOND_BRAIN_DIR']=d
    def g(*a):return subprocess.check_output(['git','-C',d,*a],env=e)
    for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):g(*a)
    head=g('rev-parse','HEAD');ino=p.stat().st_ino
    x=subprocess.run(['bash',str(SCRIPT),'sample','--by','human/test'],env=e,capture_output=True,timeout=3)
    self.assertEqual(x.returncode,0,x.stdout+x.stderr);raw=p.read_text();self.assertEqual(raw.split('---\n',2)[2],body);self.assertEqual(yaml.safe_load(raw.split('---\n')[1])['verified'][0]['by'],'human/test');self.assertEqual(p.stat().st_ino,ino);self.assertNotEqual(g('rev-parse','HEAD'),head);self.assertEqual(g('status','--porcelain'),b'');self.assertEqual(g('diff-tree','--no-commit-id','--name-only','-r','HEAD').strip(),b'brain/notes/sample.md')
if __name__=='__main__':unittest.main()
