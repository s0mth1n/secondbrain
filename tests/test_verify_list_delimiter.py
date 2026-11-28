"""An apparent closing prefix cannot establish all-verified status."""
from pathlib import Path
import os,subprocess,tempfile,unittest
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyListDelimiterTests(unittest.TestCase):
 def test_complete_marker_and_incomplete_queue(self):
  valid=['---\nBody\n','---','--- \nBody\n','---\t','--- # comment\nBody\n','---\t# comment']
  invalid=['----\nBody\n','---not-a-delimiter\nBody\n','---#adjacent\nBody\n','--- x\nBody\n','---\u00a0\nBody\n']
  for ending in valid+invalid:
   with self.subTest(ending=repr(ending)),tempfile.TemporaryDirectory() as d:
    n=Path(d)/'brain/notes';n.mkdir(parents=True);p=n/'checked.md';p.write_text('---\nverified: [synthetic]\n'+ending);raw=p.read_bytes()
    for args in (['--list'],[]):
     x=subprocess.run(['bash',str(SCRIPT),*args],env=dict(os.environ,SECOND_BRAIN_DIR=d),capture_output=True,text=True,timeout=3)
     self.assertEqual(x.returncode,0 if ending in valid else 2,x.stdout+x.stderr);self.assertEqual('All notes in brain/ are verified!' in x.stdout,ending in valid);self.assertEqual('scan is incomplete' in x.stdout,ending in invalid);self.assertEqual(p.read_bytes(),raw)
    if ending in invalid:
     q=n/'pending.md';q.write_text('---\nverified: []\n---\nBody\n');x=subprocess.run(['bash',str(SCRIPT),'--list'],env=dict(os.environ,SECOND_BRAIN_DIR=d),capture_output=True,text=True,timeout=3);self.assertEqual(x.returncode,2);self.assertIn('brain/notes/pending.md',x.stdout);self.assertIn('Total: 1 unverified note(s).',x.stdout);self.assertIn('1 source or directory',x.stderr);self.assertNotIn('All notes',x.stdout);self.assertEqual(p.read_bytes(),raw)
    self.assertFalse((Path(d)/'.git').exists());self.assertFalse((Path(d)/'.secondbrain').exists())
if __name__=='__main__':unittest.main()
