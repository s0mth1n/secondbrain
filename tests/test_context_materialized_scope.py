"""Derived scope matches are bound to exact indexed content and parser version."""
import hashlib
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock
E=Path(__file__).resolve().parents[1]/'execution'
def load(name):
 s=importlib.util.spec_from_file_location('materialized_'+name,E/(name+'.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
ctx=load('context');idx=load('indexer')
class MaterializedScopeTests(unittest.TestCase):
 def fixture(self,root,scope):
  p=root/'brain/decisions/n.md';p.parent.mkdir(parents=True,exist_ok=True)
  p.write_text('---\ntitle: Neutral\nscope:\n  '+scope+'\n---\nBody')
  db=root/'.secondbrain/vault.fts5.db';db.parent.mkdir(exist_ok=True)
  conn=sqlite3.connect(db);idx.init_db(conn);idx.upsert_note(conn,str(p),str(root),{})
  return p,db,conn
 def query(self,root,db):
  with mock.patch.multiple(ctx,VAULT_DIR=root,BRAIN_DIR=str(root/'brain'),DB_PATH=str(db)):
   return ctx.get_scoped_knowledge('aster')[0]
 def test_materialized_match_avoids_startup_parser_both_backends(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);p,db,c=self.fixture(root,'"aster, v2.0 (x)"')
   c.close()
   with mock.patch.object(ctx,'_indexed_startup_scope',side_effect=AssertionError('reparsed')):
    self.assertEqual(len(self.query(root,db)),1)
 def test_stale_hash_version_and_missing_row_reparse(self):
  for mode in ('digest','version','missing','legacy'):
   with self.subTest(mode=mode),tempfile.TemporaryDirectory() as t:
    root=Path(t);p,db,c=self.fixture(root,'aster')
    if mode=='digest':c.execute("UPDATE startup_scopes SET scope='',content_sha256='bad'")
    elif mode=='version':c.execute("UPDATE startup_scopes SET scope='',parser_version=0")
    elif mode=='missing':c.execute('DELETE FROM startup_scopes')
    else:c.execute('DROP TABLE startup_scopes')
    c.commit();c.close()
    with mock.patch.object(ctx,'_indexed_startup_scope',wraps=ctx._indexed_startup_scope) as parse:
     self.assertEqual(len(self.query(root,db)),1);self.assertGreater(parse.call_count,0)
 def test_changed_source_revalidates_and_upsert_refreshes(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);p,db,c=self.fixture(root,'aster')
   p.write_text(p.read_text().replace('aster','other'))
   self.assertEqual(self.query(root,db),[])
   idx.upsert_note(c,str(p),str(root),{});c.close()
   self.assertEqual(self.query(root,db),[])
 def test_missing_yaml_does_not_cache_empty_scope(self):
  import builtins
  original=builtins.__import__
  def no_yaml(name,*args,**kwargs):
   if name=='yaml':raise ImportError('absent')
   return original(name,*args,**kwargs)
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);p,db,c=self.fixture(root,'aster')
   c.execute('DELETE FROM startup_scopes');c.commit()
   with mock.patch('builtins.__import__',side_effect=no_yaml):
    idx.upsert_note(c,str(p),str(root),{})
   self.assertEqual(c.execute('SELECT * FROM startup_scopes').fetchall(),[])
   c.close();self.assertEqual(len(self.query(root,db)),1)
 def test_delete_clears_and_write_failure_rolls_back(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);p,db,c=self.fixture(root,'aster')
   prior=c.execute('SELECT * FROM startup_scopes').fetchall()
   p.write_text(p.read_text().replace('aster','other'))
   with mock.patch.object(idx,'_materialized_startup_scope',side_effect=RuntimeError('refuse')):
    with self.assertRaises(RuntimeError):idx.upsert_note(c,str(p),str(root),{})
   self.assertEqual(c.execute('SELECT * FROM startup_scopes').fetchall(),prior)
   idx.delete_note(c,'brain/decisions/n.md');c.commit()
   self.assertEqual(c.execute('SELECT * FROM startup_scopes').fetchall(),[]);c.close()
if __name__=='__main__':unittest.main()
