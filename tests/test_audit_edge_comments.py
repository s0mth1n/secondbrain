"""Edge audit should report policy findings rather than crash on child comments."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'

class AuditEdgeCommentTests(unittest.TestCase):
 def run_case(self,child):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);brain=root/'brain';brain.mkdir();(brain/'b.md').write_text('Body')
   source='---\nlinks:\n  - target: b\n'+child+'    rel: references\n    source_id: source\n    confidence: 1.0\n    valid_from: 2026-01-01\n---\nBody'
   p=brain/'a.md';p.write_text(source);before={x:x.read_bytes() for x in brain.glob('*.md')}
   result=subprocess.run(['bash',str(E/'audit-edges.sh'),str(brain)],capture_output=True,text=True,env=dict(os.environ,EDGE_VOCAB=str(E/'edge-vocab.txt')))
   self.assertEqual({x:x.read_bytes() for x in brain.glob('*.md')},before)
   self.assertNotIn('Traceback',result.stderr)
   return result
 def test_comment_and_indented_blank_preserve_valid_policy(self):
  for child in ('','    # annotation\n','    # annotation: with colon\n','    \n','      # deeper annotation\n','    # confidence: nonsense\n    # rel: forged\n'):
   with self.subTest(child=child):
    r=self.run_case(child);self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertIn('Typed edges: 1',r.stdout);self.assertIn('[OK]',r.stdout)
 def test_malformed_children_warn_and_remaining_fields_still_audited(self):
  for child in ('    malformed\n','    - malformed\n'):
   r=self.run_case(child)
   self.assertEqual(r.returncode,1,r.stdout+r.stderr);self.assertIn(':4: malformed edge field (expected key: value)',r.stdout)
   self.assertIn('Found 1 edge policy issue(s)',r.stdout);self.assertIn('Typed edges: 1',r.stdout)
 def test_later_policy_failure_not_hidden(self):
  r=self.run_case('    # fine\n    malformed\n    valid_until: bad\n')
  self.assertEqual(r.returncode,1);self.assertIn('malformed edge field',r.stdout);self.assertIn('valid_until must be a date',r.stdout)

if __name__=='__main__':unittest.main()
