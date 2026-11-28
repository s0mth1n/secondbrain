"""JSON timestamp rendering is standards-compliant without changing raw report rows."""
import importlib.util,json,sqlite3,subprocess,sys,tempfile,time,unittest
from pathlib import Path
E=Path(__file__).resolve().parents[1]/'execution'
s=importlib.util.spec_from_file_location('json_heat',E/'heat.py');heat=importlib.util.module_from_spec(s);s.loader.exec_module(heat)
class HeatJsonTimestampTests(unittest.TestCase):
 def test_nonfinite_and_blob_timestamps_render_null_without_changing_report(self):
  for value in (float('inf'),float('-inf'),b'bad',None,'not-a-time'):
   with self.subTest(value=value),tempfile.TemporaryDirectory() as t:
    db=Path(t)/'.secondbrain/vault.fts5.db';db.parent.mkdir()
    with sqlite3.connect(db) as c:
     c.executescript('CREATE TABLE nodes(path TEXT,title TEXT,truth_state TEXT,plane TEXT,mtime REAL);CREATE TABLE access_log(path TEXT,ts REAL);')
     c.execute('INSERT INTO nodes VALUES(?,?,?,?,?)',('brain/cold.md','Cold','active','institutional',value))
     c.execute('INSERT INTO nodes VALUES(?,?,?,?,?)',('brain/hot.md','Hot','active','institutional',1))
     c.execute('INSERT INTO access_log VALUES(?,?)',('brain/hot.md',float('inf')))
    raw=heat.report(str(db),30,10);self.assertEqual(raw[2][0]['mtime'],value)
    p=subprocess.run([sys.executable,str(E/'heat.py'),'--vault',t,'--json'],capture_output=True,text=True)
    self.assertEqual(p.returncode,0,p.stderr)
    def invalid(token):raise AssertionError(token)
    out=json.loads(p.stdout,parse_constant=invalid)
    self.assertIsNone(out['cold'][0]['mtime']);self.assertIsNone(out['hot'][0]['last_seen'])
 def test_finite_values_are_preserved(self):
  self.assertEqual(heat.json_timestamp(0),0);self.assertEqual(heat.json_timestamp(12.5),12.5)
if __name__=='__main__':unittest.main()
