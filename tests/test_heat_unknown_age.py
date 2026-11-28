"""Unknown indexed modification times are not invented dates or CLI crashes."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('unknown_heat',EXEC/'heat.py')
heat=importlib.util.module_from_spec(spec);spec.loader.exec_module(heat)

class HeatUnknownAgeTests(unittest.TestCase):
    def test_missing_and_nonfinite_age_unknown_known_unchanged(self):
        for value in [None,float('nan'),float('inf'),float('-inf')]:
            with self.subTest(value=value):self.assertEqual(heat.fmt_age(value),'age unknown')
        with mock.patch.object(heat.time,'time',return_value=864000):
            self.assertEqual(heat.fmt_age(691200),'2d ago');self.assertEqual(heat.fmt_age(900000),'0d ago')

    def test_null_mtime_human_cli_and_json_readonly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);side=root/'.secondbrain';side.mkdir();db=side/'vault.fts5.db'
            with sqlite3.connect(db) as c:
                c.executescript('CREATE TABLE access_log(path TEXT,ts REAL);CREATE TABLE nodes(path TEXT,title TEXT,truth_state TEXT,plane TEXT,mtime REAL);')
                c.execute('INSERT INTO nodes VALUES(?,?,?,?,?)',('brain/unknown.md','Unknown','active','institutional',None))
            before=db.read_bytes()
            for flags in [[],['--json']]:
                r=subprocess.run([sys.executable,str(EXEC/'heat.py'),'--vault',tmp,*flags],capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(r.stderr,'')
                if flags:self.assertIsNone(json.loads(r.stdout)['cold'][0]['mtime'])
                else:self.assertIn('age unknown',r.stdout);self.assertIn('Unknown',r.stdout)
            self.assertEqual(db.read_bytes(),before)

if __name__=='__main__':unittest.main()
