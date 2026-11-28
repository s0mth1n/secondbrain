"""Verification triage only recognizes the root verified field."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyListRootTests(unittest.TestCase):
 def test_nested_fields_do_not_hide_root_unverified_notes(self):
  cases={
   'before':'metadata:\n  verified: nested-value\nverified: []\n',
   'after':'verified: []\nmetadata:\n  verified: nested-value\n',
   'only':'metadata:\n  verified: nested-value\n',
   'tab':'metadata:\n\tverified: nested-value\nverified: []\n',
   'block':'description: |\n  verified: nested text\nverified: []\n',
   'root-inline':'verified: [human/old]\nmetadata:\n  verified: nested-value\n',
   'root-list':'metadata:\n  verified: nested-value\nverified:\n  - by: human/old\n    at: old-time\n'}
  with tempfile.TemporaryDirectory() as d:
   v=Path(d);notes=v/'brain/notes';notes.mkdir(parents=True);original={}
   for name,fm in cases.items():p=notes/(name+'.md');p.write_text('---\n'+fm+'---\nBody\n');original[p]=p.read_bytes()
   for args in (['--list'],[]):
    x=subprocess.run(['bash',str(SCRIPT),*args],env=dict(os.environ,SECOND_BRAIN_DIR=d),text=True,capture_output=True,timeout=5);self.assertEqual(x.returncode,0,x.stderr)
    for name in ('before','after','only','tab','block'):self.assertIn('brain/notes/'+name+'.md',x.stdout)
    for name in ('root-inline','root-list'):self.assertNotIn(name+'.md',x.stdout)
    self.assertIn('Total: 5 unverified note(s).',x.stdout);self.assertNotIn('All notes',x.stdout)
    for p,raw in original.items():self.assertEqual(p.read_bytes(),raw)
   self.assertFalse((v/'.git').exists());self.assertFalse((v/'.secondbrain').exists())
if __name__=='__main__':unittest.main()
