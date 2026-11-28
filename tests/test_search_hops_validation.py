"""Invalid hop operands must not trigger derived-index writes."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'

class SearchHopValidationTests(unittest.TestCase):
 def search(self,root,*args):
  return subprocess.run(['bash',str(E/'search-fts.sh'),'--query','quartz','--format','json',*args],env=dict(os.environ,SECOND_BRAIN_DIR=str(root)),capture_output=True,text=True,timeout=10)
 def fixture(self,root):
  (root/'brain/notes').mkdir(parents=True)
  (root/'brain/notes/a.md').write_text('---\ntitle: Quartz\nlinks:\n  - target: brain/notes/b.md\n    rel: related\n---\nquartz')
  (root/'brain/notes/b.md').write_text('---\ntitle: Remote\n---\nremote marker')
 def test_invalid_missing_index_no_files(self):
  for flags in [('--hops',),('--hops','bogus'),('--hops','1.5'),('--hops',' '),('--hops','--format')]:
   with self.subTest(flags=flags),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);self.fixture(root);before={str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file()}
    r=self.search(root,*flags)
    self.assertEqual(r.returncode,2,r.stderr);self.assertIn('hops',r.stderr);self.assertNotIn('Traceback',r.stderr);self.assertEqual(r.stdout,'')
    self.assertEqual({str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file()},before)
    self.assertFalse((root/'.secondbrain').exists())
 def test_existing_index_and_legacy_valid_operands(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);self.fixture(root)
   subprocess.run([sys.executable,'-B',str(E/'indexer.py'),'--rebuild',tmp],capture_output=True,check=True)
   db=root/'.secondbrain/vault.fts5.db';before=(db.read_bytes(),db.stat().st_mtime_ns)
   for value in ('bogus','1.5',' '):
    r=self.search(root,'--hops',value);self.assertEqual(r.returncode,2,r.stderr);self.assertNotIn('Traceback',r.stderr)
   groups=[('0','','-1',' -2 '),('1','+02',' 2 ','1_0','999999999999999999999999999999999999999')]
   for group in groups:
    outputs=[]
    for value in group:
     r=self.search(root,'--hops',value);self.assertEqual(r.returncode,0,r.stderr);outputs.append(json.loads(r.stdout))
    for out in outputs[1:]:self.assertEqual(out,outputs[0])
   self.assertEqual((db.read_bytes(),db.stat().st_mtime_ns),before)

if __name__=='__main__':unittest.main()
