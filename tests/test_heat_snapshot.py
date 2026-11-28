"""Heat totals and rows must describe one committed SQLite generation."""
import importlib.util,sqlite3,tempfile,unittest
from pathlib import Path
from unittest import mock
E=Path(__file__).resolve().parents[1]/'execution'
s=importlib.util.spec_from_file_location('snapshot_heat',E/'heat.py');heat=importlib.util.module_from_spec(s);s.loader.exec_module(heat)
class HeatSnapshotTests(unittest.TestCase):
 def test_writer_between_total_and_rows_does_not_mix_generations(self):
  with tempfile.TemporaryDirectory() as t:
   db=Path(t)/'heat.db';real=sqlite3.connect
   with real(db) as c:
    c.execute('PRAGMA journal_mode=WAL')
    c.executescript('CREATE TABLE nodes(path TEXT,title TEXT,truth_state TEXT,plane TEXT,mtime REAL);CREATE TABLE access_log(path TEXT,ts REAL);')
    c.executemany('INSERT INTO nodes VALUES(?,?,?,?,?)',[(p,p,'active','institutional',1) for p in ('brain/a.md','brain/b.md')])
    c.execute("INSERT INTO access_log VALUES('brain/a.md',1000)")
   reader=real(db);changed=[]
   class Cursor:
    def __init__(self,c):self.c=c
    def fetchone(self):
     row=self.c.fetchone()
     with real(db,timeout=0) as w:w.execute("INSERT INTO access_log VALUES('brain/b.md',1500)")
     changed.append(True);return row
   class Proxy:
    def __setattr__(self,n,v):
     if n=='row_factory':reader.row_factory=v
     else:object.__setattr__(self,n,v)
    def execute(self,sql,*a):
     c=reader.execute(sql,*a);return Cursor(c) if 'COUNT(DISTINCT ts)' in sql else c
    def close(self):reader.close()
   with mock.patch.object(heat.sqlite3,'connect',return_value=Proxy()),mock.patch.object(heat.time,'time',return_value=2000):total,hot,cold=heat.report(str(db),30,10)
   self.assertTrue(changed);self.assertEqual(total,1);self.assertEqual([r['path'] for r in hot],['brain/a.md']);self.assertEqual([r['path'] for r in cold],['brain/b.md'])
   with mock.patch.object(heat.time,'time',return_value=2000):
    total,hot,cold=heat.report(str(db),30,10);self.assertEqual(total,2);self.assertEqual(len(hot),2);self.assertEqual(cold,[])
if __name__=='__main__':unittest.main()
