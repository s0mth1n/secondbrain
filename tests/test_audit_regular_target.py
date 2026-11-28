"""Typed edges cannot target a directory or FIFO named like a note."""
from pathlib import Path
import os,subprocess,tempfile,unittest
SCRIPT=Path(__file__).resolve().parents[1]/'execution/audit-edges.sh'
class AuditRegularTargetTests(unittest.TestCase):
 def test_observed_target_types(self):
  for kind in ['missing','directory','fifo','dangling','regular','link-regular']:
   for target in ['target','target.md','./target.md']:
    with self.subTest(kind=kind,target=target),tempfile.TemporaryDirectory() as d:
     v=Path(d);b=v/'brain';b.mkdir();p=v/'target.md'
     if kind=='directory':p.mkdir()
     elif kind=='fifo':os.mkfifo(p)
     elif kind=='dangling':p.symlink_to(v/'missing')
     elif kind=='regular':p.write_text('# Target\n')
     elif kind=='link-regular':q=v/'referent.md';q.write_text('# Target\n');p.symlink_to(q)
     note=b/'source.md';note.write_text('---\nlinks:\n  - target: '+target+'\n    rel: references\n    source_id: fixture\n    confidence: 1\n    valid_from: 2026-01-01\n---\nBody\n');raw=note.read_bytes();x=subprocess.run(['bash',str(SCRIPT),str(b)],capture_output=True,text=True,timeout=3);valid=kind in ['regular','link-regular'];self.assertEqual(x.returncode,0 if valid else 1,x.stdout+x.stderr);self.assertEqual('target not found' in x.stdout,not valid);self.assertIn('Typed edges: 1',x.stdout);self.assertEqual(note.read_bytes(),raw);self.assertEqual(x.stderr,'')
if __name__=='__main__':unittest.main()
