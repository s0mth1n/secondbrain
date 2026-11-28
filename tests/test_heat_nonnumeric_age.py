"""Malformed timestamp types are unknown, never parsed as trustworthy dates."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('nonnumeric_heat',EXEC/'heat.py')
heat=importlib.util.module_from_spec(spec);spec.loader.exec_module(heat)

class HeatNonnumericAgeTests(unittest.TestCase):
    def test_text_and_blob_age_unknown_without_coercion(self):
        for value in ['abc','123.5','2026-11-27',b'123',bytearray(b'123')]:
            with self.subTest(value=value):self.assertEqual(heat.fmt_age(value),'age unknown')

    def test_actual_sqlite_text_and_blob_human_cli_preserves_rows(self):
        for value in ['abc',b'123']:
            with self.subTest(value=value),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);side=root/'.secondbrain';side.mkdir();db=side/'vault.fts5.db'
                with sqlite3.connect(db) as c:
                    c.executescript('CREATE TABLE access_log(path TEXT,ts REAL);CREATE TABLE nodes(path TEXT,title TEXT,truth_state TEXT,plane TEXT,mtime REAL);')
                    c.execute('INSERT INTO nodes VALUES(?,?,?,?,?)',('brain/n.md','Malformed','current','institutional',value))
                before=db.read_bytes();total,hot,cold=heat.report(str(db),30,10);self.assertEqual(cold[0]['mtime'],value)
                r=subprocess.run([sys.executable,str(EXEC/'heat.py'),'--vault',tmp],capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr);self.assertIn('age unknown',r.stdout);self.assertIn('Malformed',r.stdout);self.assertEqual(db.read_bytes(),before)

if __name__=='__main__':unittest.main()
