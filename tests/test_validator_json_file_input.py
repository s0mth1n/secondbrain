"""Diagnostic collections reach jq through files, not oversized exec arguments."""
from pathlib import Path
import json
import os
import subprocess
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'

class ValidatorJsonFileInputTests(unittest.TestCase):
 def test_four_thousand_rows_exceed_single_argument_limit(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);brain=root/'brain';brain.mkdir();p=brain/'a.md'
   p.write_text(('| [[...]] | '+('x'*60)+'\n')*4000);before=p.read_bytes()
   r=subprocess.run(['bash',str(E/'validate-wikilinks.sh'),'--json'],env=dict(os.environ,SECOND_BRAIN_DIR=tmp),capture_output=True,text=True,timeout=20)
   self.assertEqual(r.returncode,0,r.stderr);d=json.loads(r.stdout)
   self.assertEqual(d['broken_links'],[]);self.assertEqual(d['alias_mismatches'],[]);self.assertEqual(len(d['table_links']),4000)
   self.assertTrue(d['table_links'][0].startswith(str(p)+':1:'));self.assertTrue(d['table_links'][-1].startswith(str(p)+':4000:'))
   self.assertGreater(len(r.stdout.encode()),131072);self.assertEqual(p.read_bytes(),before)
 def test_file_line_conversion_matches_legacy_jq_raw_lines(self):
  # Extract the exact production serializer block, feed known diagnostic bytes.
  s=(E/'validate-wikilinks.sh').read_text();block=s[s.index('        jq -n \\\n'):s.index('\n        ;;',s.index('        jq -n \\\n'))]
  for data in (b'',b'one\n',b'one\n\n',b'\n',b'quote"\\tab\t\r\n', 'emoji😀\u2028separator\n'.encode()):
   with self.subTest(data=data),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);p=root/'rows';p.write_bytes(data)
    old=subprocess.run(['jq','-R','.'],input=data,capture_output=True,check=True)
    want=json.loads(subprocess.run(['jq','-s','.'],input=old.stdout,capture_output=True,check=True).stdout)
    env=dict(os.environ,TMP_BROKEN=str(p),TMP_TABLE_LINKS=str(p),TMP_ALIAS_MISMATCH=str(p))
    got=json.loads(subprocess.run(['bash','-c',block],env=env,capture_output=True,text=True,check=True).stdout)
    self.assertEqual(got,{k:want for k in ('broken_links','table_links','alias_mismatches')})

if __name__=='__main__':unittest.main()
