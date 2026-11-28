"""An unresolved successor edge is not an available replacement note."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('successor_conflicts',EXEC/'conflicts.py')
conflicts=importlib.util.module_from_spec(spec);spec.loader.exec_module(conflicts)

class ConflictMissingSuccessorTests(unittest.TestCase):
    def test_mixed_valid_and_missing_successors_deterministic_per_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'db'
            with sqlite3.connect(db) as c:
                c.executescript('CREATE TABLE nodes(path TEXT,title TEXT,truth_state TEXT);CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
                c.executemany('INSERT INTO nodes VALUES(?,?,?)',[('brain/old.md','Old','superseded'),('brain/valid.md','Valid','current')])
                c.executemany('INSERT INTO edges VALUES(?,?,?)',[('brain/z.md','brain/old.md','supersedes'),('brain/old.md','brain/a.md','superseded_by'),('brain/valid.md','brain/old.md','supersedes'),('brain/old.md','brain/a.md','superseded_by')])
            errors,warnings=conflicts.audit(str(db));self.assertEqual(errors,[])
            self.assertEqual(warnings,['brain/old.md is marked superseded but names missing successor brain/a.md','brain/old.md is marked superseded but names missing successor brain/z.md'])
            with sqlite3.connect(db) as c:c.execute("UPDATE nodes SET truth_state='current' WHERE path='brain/old.md'")
            self.assertFalse(any('missing successor' in w for w in conflicts.audit(str(db))[1]))

    def test_both_edge_directions_warn_missing_successor_but_not_valid_history(self):
        for rel in ['supersedes','superseded_by']:
            with self.subTest(rel=rel),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);side=root/'.secondbrain';side.mkdir();db=side/'vault.fts5.db'
                with sqlite3.connect(db) as c:
                    c.executescript('CREATE TABLE nodes(path TEXT,title TEXT,truth_state TEXT);CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
                    c.execute('INSERT INTO nodes VALUES(?,?,?)',('brain/old.md','Old','superseded'))
                    edge=('brain/new.md','brain/old.md',rel) if rel=='supersedes' else ('brain/old.md','brain/new.md',rel)
                    c.execute('INSERT INTO edges VALUES(?,?,?)',edge)
                before=db.read_bytes();errors,warnings=conflicts.audit(str(db))
                self.assertEqual(errors,[]);self.assertEqual(len(warnings),1);self.assertIn('missing successor',warnings[0]);self.assertIn('brain/new.md',warnings[0]);self.assertIn('brain/old.md',warnings[0])
                r=subprocess.run([sys.executable,str(EXEC/'conflicts.py'),'--vault',str(root),'--json'],capture_output=True,text=True)
                self.assertEqual(r.returncode,1,r.stderr);self.assertEqual(json.loads(r.stdout)['warnings'],warnings);self.assertEqual(db.read_bytes(),before)
                with sqlite3.connect(db) as c:c.execute('INSERT INTO nodes VALUES(?,?,?)',('brain/new.md','New','superseded' if rel=='supersedes' else 'current'))
                errors,warnings=conflicts.audit(str(db));self.assertFalse(any('missing successor' in w for w in warnings))

if __name__=='__main__':unittest.main()
