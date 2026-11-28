"""Invalid argv bytes must not truncate committed or uncommitted notes."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyPreencodeTests(unittest.TestCase):
 def test_invalid_utf8_refuses_before_note_write_with_exact_original_bytes(self):
  for mode in ('untracked','unstaged','staged','nonrepo'):
   with self.subTest(mode=mode),tempfile.TemporaryDirectory() as d:
    v=Path(d);n=v/'brain/notes';n.mkdir(parents=True);p=n/'sample.md';initial=b'---\nverified: []\n---\nCommitted base\n';private=b'---\nverified: []\n---\nOnly uncommitted private body\n';p.write_bytes(initial);env=dict(os.environ,SECOND_BRAIN_DIR=d,GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
    def g(*a):return subprocess.check_output(['git','-C',d,*a],env=env)
    if mode!='nonrepo':
     for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid']):g(*a)
     if mode=='untracked':(v/'sentinel').write_text('base\n');g('add','sentinel')
     else:g('add','.')
     g('commit','-qm','fixture');head=g('rev-parse','HEAD')
    p.write_bytes(private)
    if mode=='staged':g('add','brain/notes/sample.md');p.write_bytes(private+b'Additional unstaged body\n')
    before=p.read_bytes();ino=p.stat().st_ino
    if mode!='nonrepo':stage=g('ls-files','--stage');status=g('status','--porcelain')
    x=subprocess.run(['bash',str(SCRIPT),'sample','--by',b'a\xffb'],env=env,capture_output=True,timeout=3);self.assertEqual(x.returncode,2,x.stdout+x.stderr);self.assertIn(b'Verifier is not valid UTF-8',x.stderr);self.assertEqual(x.stdout,b'');self.assertEqual(p.read_bytes(),before);self.assertEqual(p.stat().st_ino,ino)
    if mode!='nonrepo':self.assertEqual(g('rev-parse','HEAD'),head);self.assertEqual(g('ls-files','--stage'),stage);self.assertEqual(g('status','--porcelain'),status)
 def test_valid_unicode_keeps_regular_file_and_hardlink_write_semantics(self):
  with tempfile.TemporaryDirectory() as d:
   v=Path(d);n=v/'brain/notes';n.mkdir(parents=True);p=n/'sample.md';p.write_text('---\nverified: []\n---\nBody\n');alias=v/'alias';os.link(p,alias);p.chmod(0o640);env=dict(os.environ,SECOND_BRAIN_DIR=d)
   x=subprocess.run(['bash',str(SCRIPT),'sample','--by','日本語'],env=env,capture_output=True,timeout=3);self.assertEqual(x.returncode,128);self.assertIn('日本語',p.read_text());self.assertEqual(alias.read_bytes(),p.read_bytes());self.assertEqual(p.stat().st_ino,alias.stat().st_ino);self.assertEqual(p.stat().st_mode & 0o777,0o640)
if __name__=='__main__':unittest.main()
