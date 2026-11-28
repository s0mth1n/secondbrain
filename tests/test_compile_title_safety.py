"""Decoded title controls and unencodable scalars cannot corrupt boot output."""
from pathlib import Path
from unittest import mock
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(os.environ.get('COMPILE_EXEC',str(Path(__file__).resolve().parents[1]/'execution')))
spec=importlib.util.spec_from_file_location('compile_safe_titles',EXEC/'compile-index.py');compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)
class CompileTitleSafetyTests(unittest.TestCase):
 def test_lone_surrogates_fallback_and_pair_decodes_with_cli_check(self):
  for value,expected in ((r'"\ud800"',r'\ud800'),(r'"\udfff"',r'\udfff'),(r'"x\ud800y"',r'x\ud800y'),(r'"\ud83d\ude00"','😀')):
   with self.subTest(value=value),tempfile.TemporaryDirectory() as tmp:
    r=Path(tmp);(r/'brain/notes').mkdir(parents=True);p=r/'brain/notes/fresh.md';raw='---\ntitle: '+value+'\n---\nBody\n';p.write_text(raw);boot=r/'BOOT_INDEX.md';boot.write_text('OLD BOOT\n');self.assertEqual(compiler.parse_frontmatter_metadata(raw,'brain/notes/fresh.md')[0],expected)
    x=subprocess.run([sys.executable,str(EXEC/'compile-index.py'),'--vault',tmp],capture_output=True,text=True,timeout=10);self.assertEqual(x.returncode,0,x.stderr);self.assertIn('- [[fresh]]: '+expected+'\n',boot.read_text());self.assertEqual(p.read_text(),raw)
    check=subprocess.run([sys.executable,str(EXEC/'compile-index.py'),'--vault',tmp,'--check'],capture_output=True,text=True,timeout=10);self.assertEqual(check.returncode,0,check.stderr)
 def test_every_decoded_control_is_identity_only_not_raw_catalog_bytes(self):
  for code in (*range(32),127,0x85,0x2028,0x2029):
   with self.subTest(code=code),tempfile.TemporaryDirectory() as tmp:
    r=Path(tmp);(r/'brain/notes').mkdir(parents=True);title='left'+chr(code)+'right';raw='---\ntitle: '+json.dumps(title)+'\n---\nBody';(r/'brain/notes/fresh.md').write_text(raw);self.assertEqual(compiler.parse_frontmatter_metadata(raw,'brain/notes/fresh.md')[0],title);catalog=compiler.compile_boot_index(tmp);self.assertIn('- [[fresh]]: left right\n',catalog);self.assertNotIn(chr(code),catalog) if code!=10 else None;self.assertEqual(len([s for s in catalog.splitlines() if s.startswith('- [[')]),1)
 def test_encoding_failure_before_output_open_preserves_old_catalog(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'BOOT_INDEX.md';p.write_bytes(b'OLD BOOT\n');before=p.stat()
   with mock.patch.object(compiler,'compile_boot_index',return_value='invalid\ud800'),mock.patch.object(sys,'argv',['compile-index.py','--vault',tmp]):
    with self.assertRaises(UnicodeEncodeError):compiler.main()
   self.assertEqual(p.read_bytes(),b'OLD BOOT\n');self.assertEqual(p.stat().st_ino,before.st_ino);self.assertEqual(p.stat().st_mtime_ns,before.st_mtime_ns)
if __name__=='__main__':unittest.main()
