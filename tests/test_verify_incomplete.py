"""Incomplete verification scans cannot announce all-verified confidence."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyIncompleteTests(unittest.TestCase):
 def test_incomplete_sources_and_complete_controls(self):
  for mode in ('fifo','bad','long','missing','mixed','verified','empty'):
   with self.subTest(mode=mode),tempfile.TemporaryDirectory() as d:
    v=Path(d);n=v/'brain/notes'
    if mode!='missing':n.mkdir(parents=True)
    if mode=='fifo':os.mkfifo(n/'private-special.md')
    if mode=='bad':(n/'private-bad.md').write_text('Private body without frontmatter\n')
    if mode=='long':(n/'private-long.md').write_text('---\ndescription: '+('x'*4100)+'\nverified: []\n---\nBody\n')
    if mode=='mixed':os.mkfifo(n/'private-special.md');(n/'ordinary.md').write_text('---\nverified: []\n---\nBody\n')
    if mode=='verified':(n/'ordinary.md').write_text('---\nverified: [human/old]\n---\nBody\n')
    before={p:p.read_bytes() for p in n.glob('*.md') if p.is_file()}
    x=subprocess.run(['bash',str(SCRIPT),'--list'],env=dict(os.environ,SECOND_BRAIN_DIR=d),text=True,capture_output=True,timeout=3)
    if mode in ('verified','empty'):self.assertEqual(x.returncode,0,x.stderr);self.assertIn('All notes in brain/ are verified!',x.stdout);self.assertEqual(x.stderr,'')
    else:
     self.assertEqual(x.returncode,2,x.stdout+x.stderr);self.assertNotIn('All notes in brain/ are verified!',x.stdout);self.assertIn('Verification scan incomplete: 1',x.stderr);self.assertNotIn('private-',x.stdout+x.stderr);self.assertNotIn('Private body',x.stdout+x.stderr)
     if mode=='mixed':self.assertIn('brain/notes/ordinary.md',x.stdout);self.assertIn('Total: 1 unverified',x.stdout)
     else:self.assertIn('scan is incomplete',x.stdout)
    for p,raw in before.items():self.assertEqual(p.read_bytes(),raw)
if __name__=='__main__':unittest.main()
