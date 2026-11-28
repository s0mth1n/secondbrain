"""Cold telemetry oldest-first ties are stable before the result cap."""
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('stable_cold',EXEC/'heat.py')
heat=importlib.util.module_from_spec(spec);spec.loader.exec_module(heat)

class HeatStableColdTests(unittest.TestCase):
    def test_equal_mtime_insertion_permutations_use_binary_path_order(self):
        paths=['brain/z.md','brain/a.md','brain/M.md']
        for order in [paths,paths[::-1],[paths[1],paths[0],paths[2]]]:
            with self.subTest(order=order),tempfile.TemporaryDirectory() as tmp:
                db=Path(tmp)/'db'
                with sqlite3.connect(db) as c:
                    c.executescript('CREATE TABLE access_log(path TEXT,ts REAL);CREATE TABLE nodes(path TEXT,title TEXT,truth_state TEXT,plane TEXT,mtime REAL);')
                    c.executemany('INSERT INTO nodes VALUES(?,?,?,?,?)',[(p,p,'current','institutional',100) for p in order])
                    c.execute('INSERT INTO nodes VALUES(?,?,?,?,?)',('brain/old.md','Old','current','institutional',50))
                    c.execute('INSERT INTO nodes VALUES(?,?,?,?,?)',('brain/README.md','Readme','current','institutional',0))
                    c.execute('INSERT INTO nodes VALUES(?,?,?,?,?)',('brain/dead.md','Dead','deprecated','institutional',0))
                before=db.read_bytes()
                for limit in [1,2,3,10]:
                    total,hot,cold=heat.report(str(db),30,limit)
                    self.assertEqual([r['path'] for r in cold],(['brain/old.md']+sorted(paths))[:limit]);self.assertEqual((total,hot),(0,[]))
                self.assertEqual(db.read_bytes(),before)

if __name__=='__main__':unittest.main()
