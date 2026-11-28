"""Nodes and edges from one audit must belong to one SQLite read snapshot."""
import importlib.util,sqlite3,tempfile,unittest
from pathlib import Path
from unittest import mock
E=Path(__file__).resolve().parents[1]/'execution'
s=importlib.util.spec_from_file_location('snapshot_conflicts',E/'conflicts.py');audit=importlib.util.module_from_spec(s);s.loader.exec_module(audit)
class ConflictSnapshotTests(unittest.TestCase):
 def test_concurrent_generation_does_not_mix_old_nodes_with_new_edges(self):
  with tempfile.TemporaryDirectory() as t:
   db=Path(t)/'audit.db'
   with sqlite3.connect(db) as c:
    c.execute('PRAGMA journal_mode=WAL')
    c.executescript('CREATE TABLE nodes(path TEXT,title TEXT,truth_state TEXT);CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
    c.executemany('INSERT INTO nodes VALUES(?,?,?)',[('brain/a.md','A','active'),('brain/b.md','B','active')])
   real=sqlite3.connect;reader=real(db);reader.row_factory=sqlite3.Row;changed=[]
   class Proxy:
    def __setattr__(self,name,value):
     if name=='row_factory':reader.row_factory=value
     else:object.__setattr__(self,name,value)
    def execute(self,sql,*args):
     cur=reader.execute(sql,*args)
     if sql.startswith('SELECT path, title, truth_state'):
      rows=cur.fetchall()
      with real(db,timeout=0) as w:
       w.execute("UPDATE nodes SET truth_state='superseded' WHERE path='brain/b.md'")
       w.execute("INSERT INTO edges VALUES('brain/a.md','brain/b.md','contradicts')")
       w.execute("INSERT INTO edges VALUES('brain/a.md','brain/b.md','supersedes')")
      changed.append(True);return rows
     return cur
    def close(self):reader.close()
   with mock.patch.object(audit.sqlite3,'connect',return_value=Proxy()):errors,warnings=audit.audit(str(db))
   self.assertTrue(changed);self.assertEqual((errors,warnings),([],[]))
   self.assertEqual(audit.audit(str(db)),([],[]))
if __name__=='__main__':unittest.main()
