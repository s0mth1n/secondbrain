"""CLI lineage traversal belongs to one committed graph generation."""
import contextlib,importlib.util,io,json,sqlite3,tempfile,unittest
from pathlib import Path
from unittest import mock
E=Path(__file__).resolve().parents[1]/'execution'
s=importlib.util.spec_from_file_location('snapshot_lineage',E/'lineage.py');lineage=importlib.util.module_from_spec(s);s.loader.exec_module(lineage)
class LineageSnapshotTests(unittest.TestCase):
 def test_writer_after_root_lookup_does_not_mix_new_edges_with_old_root(self):
  with tempfile.TemporaryDirectory() as t:
   db=Path(t)/'graph.db';real=sqlite3.connect
   with real(db) as c:
    c.execute('PRAGMA journal_mode=WAL')
    c.executescript('CREATE TABLE nodes(path TEXT,title TEXT,type TEXT,truth_state TEXT,stale_after TEXT);CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
    c.executemany('INSERT INTO nodes VALUES(?,?,?,?,?)',[('brain/a.md','Old A','decision','active',''),('brain/b.md','B','decision','active','')])
   conn=real(db);original=lineage.get_node_metadata;changed=[]
   def lookup(*a,**kw):
    result=original(*a,**kw)
    if not changed:
     with real(db,timeout=0) as w:
      w.execute("UPDATE nodes SET title='New A' WHERE path='brain/a.md'")
      w.execute("INSERT INTO edges VALUES('brain/a.md','brain/b.md','references')")
     changed.append(True)
    return result
   out=io.StringIO()
   with mock.patch.object(lineage,'DB_PATH',str(db)),mock.patch.object(lineage.sqlite3,'connect',return_value=conn),mock.patch.object(lineage,'get_node_metadata',side_effect=lookup),mock.patch('sys.argv',['lineage.py','brain/a.md','--json']),contextlib.redirect_stdout(out):lineage.main()
   result=json.loads(out.getvalue());self.assertEqual(result['nodes']['brain/a.md']['title'],'Old A');self.assertEqual(result['edges'],[])
   with real(db) as c:self.assertEqual(lineage.trace_graph(c,'brain/a.md')[0]['brain/a.md']['title'],'New A')
if __name__=='__main__':unittest.main()
