"""A legacy NULL log path cannot hide every cold note through SQL NOT IN."""
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('null_heat',EXEC/'heat.py')
heat=importlib.util.module_from_spec(spec);spec.loader.exec_module(heat)

class HeatNullHistoryTests(unittest.TestCase):
    def test_null_log_path_does_not_suppress_unretrieved_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'db'
            with sqlite3.connect(db) as c:
                c.executescript('CREATE TABLE nodes(path TEXT,title TEXT,truth_state TEXT,plane TEXT,mtime REAL);CREATE TABLE access_log(path TEXT,ts REAL);')
                c.executemany('INSERT INTO nodes VALUES(?,?,?,?,?)',[(f'brain/{n}.md',n,'active','institutional',i) for i,n in enumerate(['cold','hot','other'])])
                now=time.time();c.executemany('INSERT INTO access_log VALUES(?,?)',[(None,now),('brain/hot.md',now),('brain/cold.md',now-40*86400)])
            before=db.read_bytes()
            total,hot,cold=heat.report(str(db),30,10)
            self.assertEqual(total,1);self.assertEqual([r['path'] for r in hot],['brain/hot.md'])
            self.assertEqual([r['path'] for r in cold],['brain/cold.md','brain/other.md'])
            self.assertEqual([r['path'] for r in heat.report(str(db),30,1)[2]],['brain/cold.md'])
            self.assertEqual(db.read_bytes(),before)
            with sqlite3.connect(db) as c:c.execute('DELETE FROM access_log WHERE path IS NULL')
            self.assertEqual(heat.report(str(db),30,10),(total,hot,cold))

if __name__=='__main__':unittest.main()
