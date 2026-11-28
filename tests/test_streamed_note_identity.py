"""Streaming framing preserves early identities without vault-wide size failure."""
from pathlib import Path
import inspect
import io
import importlib.util
import sqlite3
import subprocess
import sys
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(E))
import indexer
import store

class StreamedIdentityTests(unittest.TestCase):
 def test_duplicate_self_contained_readers_have_exact_source_parity(self):
  self.assertEqual(inspect.getsource(indexer._opening_identity_head),inspect.getsource(store._opening_identity_head))
 def test_early_aliases_large_prefix_variants_and_hr_availability(self):
  shapes=['\ufeff---\nwiki_key: chosen\n---\nBody','\n \t\n---\nwiki_key: chosen\n---\nBody','---\nwiki_key: chosen\npadding: '+('x'*600000)+'\n---\nBody','---\r\nwiki_key: chosen\r\npadding: '+('界'*600000)+'\r\n---\r\nBody','---\rwiki_key: chosen\r---\rBody']
  for raw in shapes:
   with self.subTest(shape=raw[:40]),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);(root/'brain').mkdir();(root/'brain/target.md').write_text(raw)
    (root/'brain/source.md').write_text('---\ntitle: Source\n---\n[[chosen]]')
    (root/'brain/hr.md').write_text('---\n'+('x'*600000))
    self.assertEqual(indexer.build_slug_map(tmp).get('chosen'),'brain/target.md')
    self.assertEqual(store.read_note(tmp,'chosen')['path'],'brain/target.md')
    self.assertEqual(store.read_note(tmp,'Source')['path'],'brain/source.md')
    result=subprocess.run([sys.executable,'-B',str(E/'indexer.py'),'--rebuild',tmp],capture_output=True,text=True)
    self.assertEqual(result.returncode,0,result.stderr)
    with sqlite3.connect(root/'.secondbrain/vault.fts5.db') as db:self.assertEqual(db.execute('SELECT source_path,target_path FROM edges').fetchall(),[('brain/source.md','brain/target.md')])
 def test_boundaries_fake_closing_chunks_eof_and_legacy_identity_window(self):
  class Bounded(io.StringIO):
   def readline(self,size=-1):
    assert size==4096
    return super().readline(size)
  for padding in (2047,2048,4090,4091,4092,4093,4094,4095,4096,499980,499999,500000,600000):
   for ending in ('\n---','\n---\n','\n--- \t\n'):
    raw='---\nwiki_key: chosen\npadding: '+('x'*padding)+ending
    self.assertIn('wiki_key: chosen',indexer._opening_identity_head(Bounded(raw)))
   raw='---\nwiki_key: chosen\npadding: '+('x'*padding)+'\n---abc\nBody'
   self.assertIsNone(indexer._opening_identity_head(Bounded(raw)))
  self.assertIsNone(indexer._opening_identity_head(Bounded('---\nwiki_key: fake\n'+('x'*600000))))
  raw='---\npadding: '+('x'*3000)+'\nwiki_key: late\n---\nBody'
  self.assertNotIn('wiki_key: late',indexer._opening_identity_head(Bounded(raw)))
 def test_minimal_copied_and_spec_loaded_indexer_need_no_helper(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'indexer.py';p.write_bytes((E/'indexer.py').read_bytes())
   code="import sys,importlib.util;spec=importlib.util.spec_from_file_location('isolated',sys.argv[1]);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);print('ok')"
   result=subprocess.run([sys.executable,'-B','-c',code,str(p)],cwd=tmp,capture_output=True,text=True)
   self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(result.stdout,'ok\n')

if __name__=='__main__':unittest.main()
