"""Advisory ties have a stable path order before the result cap."""
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('tie_dedup',EXEC/'dedup.py')
dedup=importlib.util.module_from_spec(spec);spec.loader.exec_module(dedup)

class DedupStableTiesTests(unittest.TestCase):
    def test_permuted_equal_scores_apply_path_tie_before_limit(self):
        paths=['brain/z.md','brain/a.md','brain/M.md']
        for order in [paths,list(reversed(paths)),[paths[1],paths[0],paths[2]]]:
            with self.subTest(order=order),tempfile.TemporaryDirectory() as tmp:
                db=Path(tmp)/'index.db'
                with sqlite3.connect(db) as c:
                    c.executescript('CREATE TABLE nodes(path TEXT,title TEXT);CREATE VIRTUAL TABLE vault USING fts5(path UNINDEXED,title);')
                    c.executemany('INSERT INTO nodes VALUES(?,?)',[(p,'quartz candidate') for p in order])
                    c.executemany('INSERT INTO vault VALUES(?,?)',[(p,'quartz candidate') for p in order])
                before=db.read_bytes()
                for limit in [0,1,2,20,-1]:
                    result=dedup.find_duplicates('quartz proposed',db_path=str(db),limit=limit)
                    expected=sorted(paths) if limit<0 else sorted(paths)[:limit]
                    self.assertEqual([r['path'] for r in result['similar']],expected)
                    self.assertEqual([r['rank'] for r in result['similar']],list(range(1,len(expected)+1)))
                    self.assertEqual(result['hard'],[])
                excluded=dedup.find_duplicates('quartz proposed',db_path=str(db),limit=1,exclude_path='brain/M.md')
                self.assertEqual([r['path'] for r in excluded['similar']],['brain/a.md'])
                self.assertEqual(db.read_bytes(),before)

if __name__=='__main__':unittest.main()
