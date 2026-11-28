"""Scope preparation reuses content hashes and does not own the writer slot."""
import test_context_materialized_scope as base
idx,ctx=base.idx,base.ctx
from pathlib import Path
import tempfile,sqlite3,unittest
from unittest import mock
class PreparedScopeTests(unittest.TestCase):
 fixture=base.MaterializedScopeTests.fixture
 query=base.MaterializedScopeTests.query
 def test_unchanged_rebuild_reuses_and_changed_only_parses_changed_bytes(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);p,db,c=self.fixture(root,'aster, v2.0 (x)');c.close()
   with mock.patch.object(idx,'_materialized_startup_scope',side_effect=AssertionError('reparse')):
    idx.rebuild_index(str(root),str(db))
   p.write_text(p.read_text().replace('aster','other'))
   with mock.patch.object(idx,'_materialized_startup_scope',wraps=idx._materialized_startup_scope) as parse:
    idx.rebuild_index(str(root),str(db));self.assertEqual(parse.call_count,1)
   self.assertEqual(self.query(root,db),[])
 def test_cold_parse_runs_without_writer_lock(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);p,db,c=self.fixture(root,'aster');c.execute('DELETE FROM startup_scopes');c.commit();c.close()
   original=idx._materialized_startup_scope
   def parse(raw):
    with sqlite3.connect(db,timeout=0) as other:
     other.execute('BEGIN IMMEDIATE');other.rollback()
    return original(raw)
   with mock.patch.object(idx,'_materialized_startup_scope',side_effect=parse):idx.rebuild_index(str(root),str(db))
   self.assertEqual(len(self.query(root,db)),1)
 def test_change_after_preflight_does_not_reuse_stale_scope(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);p,db,c=self.fixture(root,'aster');c.close();original=idx._prepare_startup_scopes
   def prepare(*a):
    result=original(*a);p.write_text(p.read_text().replace('aster','other'));return result
   with mock.patch.object(idx,'_prepare_startup_scopes',side_effect=prepare):idx.rebuild_index(str(root),str(db))
   self.assertEqual(self.query(root,db),[])
if __name__=='__main__':unittest.main()
