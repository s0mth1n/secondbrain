"""Graph alias scope matches complete bounded opening metadata identity."""
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(E))
import indexer
import store

class WikiOpeningMetadataTests(unittest.TestCase):
 def cli(self,root,*args):
  return subprocess.run([sys.executable,'-B',str(E/'indexer.py'),*args,str(root)],capture_output=True,text=True,timeout=10)
 def rows(self,root):
  with sqlite3.connect(root/'.secondbrain/vault.fts5.db') as db:
   return db.execute('SELECT source_path,target_path,rel FROM edges ORDER BY 1,2,3').fetchall()
 def test_body_unclosed_and_clipped_headers_never_supply_alias(self):
  for raw in ('# Plain\nwiki_key: policy\n','---\ntitle: Decoy\n---\nwiki_key: policy\n','---\ntitle: Decoy\n---\n```yaml\nwiki_key: policy\n```\n','---\nwiki_key: policy\nBody','---junk\nwiki_key: policy\n---\nBody'):
   with self.subTest(raw=raw[:70]),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);(root/'brain').mkdir();(root/'brain/decoy.md').write_text(raw)
    (root/'brain/source.md').write_text('---\ntitle: Source\n---\n[[policy]] [[brain/decoy.md]]')
    self.assertNotIn('policy',indexer.build_slug_map(tmp))
    with self.assertRaises(FileNotFoundError):store.read_note(tmp,'policy')
    result=self.cli(root,'--rebuild');self.assertEqual(result.returncode,0,result.stderr)
    self.assertEqual(self.rows(root),[('brain/source.md','brain/decoy.md','wikilink')])
 def test_valid_scope_first_field_and_literal_scalar_semantics_survive(self):
  for raw,key in [("---\nwiki_key: O'Brien\n---\nBody", "O'Brien"),('--- \t\nwiki_key: "alpha\u2028omega"\n---\t\nBody','alpha\u2028omega'),('---\nwiki_key: first\nwiki_key: second\n---\nBody','first'),('---\nwiki_key: last\n---','last')]:
   with self.subTest(key=key),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);(root/'brain').mkdir();(root/'brain/target.md').write_text(raw)
    mapping=indexer.build_slug_map(tmp)
    self.assertEqual(mapping.get(key),'brain/target.md')
    self.assertEqual(store.read_note(tmp,key)['path'],'brain/target.md')
 def test_body_lookalike_does_not_create_false_collision_or_retarget(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'brain').mkdir()
   real=root/'brain/real.md';real.write_text('---\nwiki_key: chosen\n---\nReal')
   decoy=root/'brain/decoy.md';decoy.write_text('---\ntitle: Decoy\n---\nwiki_key: chosen\n')
   source=root/'brain/source.md';source.write_text('---\ntitle: Source\n---\n[[chosen]]')
   result=self.cli(root,'--rebuild');self.assertEqual(result.returncode,0,result.stderr)
   self.assertEqual(self.rows(root),[('brain/source.md','brain/real.md','wikilink')])
   before=source.read_bytes();real.write_text('---\nwiki_key: retired\n---\nReal')
   result=self.cli(root,'--upsert',str(real));self.assertEqual(result.returncode,0,result.stderr)
   self.assertEqual(self.rows(root),[]);self.assertEqual(source.read_bytes(),before)
   decoy.write_text('---\nwiki_key: chosen\n---\nReal metadata')
   result=self.cli(root,'--upsert',str(decoy));self.assertEqual(result.returncode,0,result.stderr)
   self.assertEqual(self.rows(root),[('brain/source.md','brain/decoy.md','wikilink')])

if __name__=='__main__':unittest.main()
