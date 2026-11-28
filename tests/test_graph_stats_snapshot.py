"""Topology rows must come from one committed graph and release the reader."""
import contextlib,importlib.util,io,json,sqlite3,tempfile,unittest
from pathlib import Path
from unittest import mock
E=Path(__file__).resolve().parents[1]/'execution'
s=importlib.util.spec_from_file_location('snapshot_stats',E/'graph-stats.py');stats=importlib.util.module_from_spec(s);s.loader.exec_module(stats)
class GraphStatsSnapshotTests(unittest.TestCase):
 def test_new_nodes_and_edges_committed_between_queries_do_not_look_unresolved(self):
  with tempfile.TemporaryDirectory() as t:
   db=Path(t)/'graph.db';real=sqlite3.connect
   with real(db) as c:
    c.execute('PRAGMA journal_mode=WAL')
    c.executescript('CREATE TABLE nodes(path TEXT,title TEXT,type TEXT,plane TEXT);CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
    c.execute("INSERT INTO nodes VALUES('brain/a.md','A','concept','institutional')")
   reader=real(db);closed=[]
   class Cursor:
    def __init__(self,c):self.c=c
    def fetchall(self):
     rows=self.c.fetchall()
     with real(db,timeout=0) as w:
      w.execute("INSERT INTO nodes VALUES('brain/b.md','B','concept','institutional')")
      w.execute("INSERT INTO edges VALUES('brain/a.md','brain/b.md','references')")
     return rows
   class Proxy:
    def execute(self,sql,*a):
     c=reader.execute(sql,*a);return Cursor(c) if sql.startswith('SELECT path, title') else c
    def close(self):closed.append(True);reader.close()
   out=io.StringIO()
   with mock.patch.object(stats,'FTS_DB',str(db)),mock.patch.object(stats.sqlite3,'connect',return_value=Proxy()),mock.patch('sys.argv',['graph-stats.py','--json']),contextlib.redirect_stdout(out):stats.main()
   r=json.loads(out.getvalue());self.assertEqual(r['unresolved_edges'],[]);self.assertEqual((r['total_nodes'],r['total_edges']),(1,0));self.assertEqual(closed,[True])
 def test_query_failures_close_and_propagate(self):
  for at in (1,2,3):
   with self.subTest(at=at):
    c=mock.MagicMock();error=sqlite3.OperationalError('refused');calls=0
    def execute(*a):
     nonlocal calls
     calls+=1
     if calls==at:raise error
     return mock.MagicMock()
    c.execute.side_effect=execute
    with mock.patch.object(stats.os.path,'isfile',return_value=True),mock.patch.object(stats.sqlite3,'connect',return_value=c):
     with self.assertRaises(sqlite3.OperationalError) as caught:stats.main()
    self.assertIs(caught.exception,error);c.close.assert_called_once()
if __name__=='__main__':unittest.main()
