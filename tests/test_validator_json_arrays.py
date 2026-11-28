"""Validator JSON fields are arrays of diagnostic strings, not JSON strings."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'

class ValidatorJsonArrayTests(unittest.TestCase):
 def run_validator(self,root,scan,fmt):
  return subprocess.run(['bash',str(E/'validate-wikilinks.sh'),str(scan),fmt],env=dict(os.environ,SECOND_BRAIN_DIR=str(root)),capture_output=True,text=True,timeout=15)
 def test_empty_arrays_and_legacy_json_exit(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);brain=root/'brain';brain.mkdir();(brain/'a.md').write_text('No links')
   r=self.run_validator(root,brain,'--json');self.assertEqual(r.returncode,0,r.stderr)
   self.assertEqual(json.loads(r.stdout),dict(broken_links=[],table_links=[],alias_mismatches=[]))
 def test_all_categories_file_and_directory_and_source_bytes(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);brain=root/'brain';brain.mkdir()
   (brain/'target.md').write_text('---\ntitle: Target\n---\nBody')
   p=brain/'source.md';p.write_text('| [[target|Wrong]] |\n[[missing"quote]]\n[[target|Other]]\n')
   before={x:x.read_bytes() for x in brain.glob('*.md')}
   for scan in (p,brain):
    r=self.run_validator(root,scan,'--json');self.assertEqual(r.returncode,0,r.stderr);d=json.loads(r.stdout)
    self.assertEqual(set(d),{'broken_links','table_links','alias_mismatches'})
    self.assertTrue(all(isinstance(v,list) and all(isinstance(x,str) for x in v) for v in d.values()))
    self.assertEqual(d['broken_links'],['missing"quote']);self.assertEqual(len(d['table_links']),1);self.assertEqual(len(d['alias_mismatches']),2)
    summary=self.run_validator(root,scan,'--summary');self.assertEqual(summary.returncode,1)
    self.assertIn('Broken links:      1',summary.stdout);self.assertIn('Table-embedded:    1',summary.stdout);self.assertIn('Alias mismatches:  2',summary.stdout)
   self.assertEqual({x:x.read_bytes() for x in brain.glob('*.md')},before)

if __name__=='__main__':unittest.main()
