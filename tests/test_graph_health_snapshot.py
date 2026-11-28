"""Graph-health projection cannot manufacture nodes from a later generation."""
import importlib.util,sqlite3,tempfile,unittest
from pathlib import Path
from unittest import mock
E=Path(__file__).resolve().parents[1]/'execution'
s=importlib.util.spec_from_file_location('snapshot_health',E/'graph-health.py');health=importlib.util.module_from_spec(s);s.loader.exec_module(health)
class GraphHealthSnapshotTests(unittest.TestCase):
 def test_wal_writer_between_nodes_and_edges_keeps_one_generation(self):
  with tempfile.TemporaryDirectory() as t:
   db=Path(t)/'graph.db';real=sqlite3.connect
   with real(db) as c:
    c.execute('PRAGMA journal_mode=WAL');c.executescript('CREATE TABLE nodes(path TEXT);CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
    c.execute("INSERT INTO nodes VALUES('brain/a.md')")
   reader=real(db);closed=[]
   class Proxy:
    def __setattr__(self,n,v):
     if n=='row_factory':reader.row_factory=v
     else:object.__setattr__(self,n,v)
    def execute(self,sql,*a):
     c=reader.execute(sql,*a)
     if sql=='SELECT path FROM nodes':
      rows=c.fetchall()
      with real(db,timeout=0) as w:
       w.execute("INSERT INTO nodes VALUES('brain/b.md')");w.execute("INSERT INTO edges VALUES('brain/a.md','brain/b.md','references')")
      return rows
     return c
    def close(self):closed.append(True);reader.close()
   with mock.patch.object(health,'DB',db),mock.patch.object(health.sqlite3,'connect',return_value=Proxy()):nodes,edges=health.load()
   self.assertEqual(nodes,['brain/a.md']);self.assertEqual(edges,[]);self.assertEqual(closed,[True])
 def test_query_error_and_interrupt_close_once(self):
  for at in (1,2,3):
   for error in (sqlite3.OperationalError('refused'),KeyboardInterrupt()):
    with self.subTest(at=at,error=type(error).__name__):
     c=mock.MagicMock();calls=0
     def execute(*a):
      nonlocal calls
      calls+=1
      if calls==at:raise error
      return mock.MagicMock()
     c.execute.side_effect=execute
     with mock.patch.object(health,'DB',mock.MagicMock()),mock.patch.object(health.sqlite3,'connect',return_value=c):
      with self.assertRaises(type(error)) as caught:health.load()
     self.assertIs(caught.exception,error);c.close.assert_called_once()
if __name__=='__main__':unittest.main()
