"""Empty verification comments and spaced lists do not imply a verifier."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyEmptyFormsTests(unittest.TestCase):
 def test_empty_normalization_preserves_nonempty_and_quoted_controls(self):
  cases={'plain':'[]','commented':'[] # awaiting review','spaced':'[ ]','tabbed':'[\t ]\t# awaiting review','comment':'# awaiting review','empty':'','quoted':'"[] # literal"','singlequoted':"'# literal'",'nonempty':'[human/old] # checked','scalar':'human/old','adjacent':'[]#legacy-literal'}
  unverified={'plain','commented','spaced','tabbed','comment','empty'}
  with tempfile.TemporaryDirectory() as d:
   n=Path(d)/'brain/notes';n.mkdir(parents=True);original={}
   for name,value in cases.items():p=n/(name+'.md');p.write_text('---\nverified: '+value+'\n---\nBody\n');original[p]=p.read_bytes()
   # A comment-only root may still have genuine old-policy block entries.
   p=n/'block.md';p.write_text('---\nverified: # entries below\n  - by: human/old\n    at: old-time\n---\nBody\n');original[p]=p.read_bytes()
   for args in (['--list'],[]):
    x=subprocess.run(['bash',str(SCRIPT),*args],env=dict(os.environ,SECOND_BRAIN_DIR=d),text=True,capture_output=True,timeout=3);self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(x.stderr,'')
    for name in cases:
     if name in unverified:self.assertIn('brain/notes/'+name+'.md',x.stdout)
     else:self.assertNotIn('brain/notes/'+name+'.md',x.stdout)
    self.assertNotIn('brain/notes/block.md',x.stdout);self.assertIn('Total: 6 unverified note(s).',x.stdout)
    for p,raw in original.items():self.assertEqual(p.read_bytes(),raw)
if __name__=='__main__':unittest.main()
