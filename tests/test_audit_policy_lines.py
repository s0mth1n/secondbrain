"""Ordinary-LF per-edge policy warnings point at the target source line."""
from pathlib import Path
import os
import re
import subprocess
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'

class AuditPolicyLineTests(unittest.TestCase):
 def test_multi_edge_all_policy_messages_and_malformed_bases(self):
  text=('---\ntitle: Example\nlinks:\n'
        '  - target: missing\n'
        '    rel: unsupported\n    source_id: null\n    confidence: nope\n    valid_from: bad\n    valid_until: bad\n'
        '    malformed\n'
        '  - target: missing\n'
        '    rel: unsupported\n    source_id: null\n    confidence: nope\n    valid_from: bad\n    valid_until: bad\n'
        '---\nBody')
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)/'brain';root.mkdir();p=root/'a.md';p.write_text(text);before=p.read_bytes()
   r=subprocess.run(['bash',str(E/'audit-edges.sh'),str(p.parent)],env=dict(os.environ,EDGE_VOCAB=str(E/'edge-vocab.txt')),capture_output=True,text=True)
   self.assertEqual(r.returncode,1,r.stderr);self.assertEqual(r.stderr,'');self.assertEqual(p.read_bytes(),before)
   warnings=[x for x in r.stdout.splitlines() if x.startswith('[WARN] '+str(p)+':')]
   targets=[i for i,line in enumerate(text.split('\n'),1) if line.startswith('  - target:')]
   malformed=next(i for i,line in enumerate(text.split('\n'),1) if line=='    malformed')
   malformed_warnings=[x for x in warnings if 'malformed edge field' in x]
   self.assertEqual(len(malformed_warnings),1);self.assertIn(f'{p}:{malformed}:',malformed_warnings[0])
   policy=[x for x in warnings if 'malformed edge field' not in x]
   lines=[int(re.search(r':(\d+):',x[len('[WARN] '+str(p)):]).group(1)) for x in policy]
   self.assertEqual(lines.count(targets[0]),6);self.assertEqual(lines.count(targets[1]),7)
   self.assertEqual(set(lines),set(targets));self.assertIn('Typed edges: 2',r.stdout)
 def test_missing_target_on_first_possible_edge_line(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)/'brain';root.mkdir();p=root/'a.md';p.write_text('---\nlinks:\n  - target: absent\n    rel: references\n    source_id: source\n    confidence: 1\n    valid_from: 2026-01-01\n---\n')
   r=subprocess.run(['bash',str(E/'audit-edges.sh'),str(p.parent)],capture_output=True,text=True)
   self.assertEqual(r.returncode,1);self.assertIn(f'{p}:3: target not found',r.stdout)

if __name__=='__main__':unittest.main()
