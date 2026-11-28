"""SQLite audit failures are CLI errors, not traceback warning status."""
from pathlib import Path
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'

class ConflictSqliteErrorTests(unittest.TestCase):
 def run_cli(self,root,*flags):return subprocess.run([sys.executable,'-B',str(E/'conflicts.py'),'--vault',str(root),*flags],capture_output=True,text=True,timeout=10)
 def test_corrupt_and_missing_schema_errors_both_formats(self):
  for shape in ('corrupt','schema'):
   with self.subTest(shape=shape),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);(root/'.secondbrain').mkdir();db=root/'.secondbrain/vault.fts5.db'
    if shape=='corrupt':db.write_bytes(b'not sqlite')
    else:
     with sqlite3.connect(db) as c:c.execute('CREATE TABLE unrelated(value TEXT)')
    before=(db.read_bytes(),db.stat().st_mtime_ns)
    for flags in ((),('--json',)):
     r=self.run_cli(root,*flags);self.assertEqual(r.returncode,2,r.stderr);self.assertEqual(r.stderr,'');self.assertIn('conflict audit incomplete',r.stdout);self.assertNotIn('Traceback',r.stdout)
     if flags:
      d=json.loads(r.stdout);self.assertEqual(d['warnings'],[]);self.assertEqual(len(d['errors']),1)
    self.assertEqual((db.read_bytes(),db.stat().st_mtime_ns),before)
 def test_missing_warning_clean_and_real_supersession_cycle(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);r=self.run_cli(root,'--json');self.assertEqual(r.returncode,1);self.assertEqual(json.loads(r.stdout)['errors'],[])
   (root/'.secondbrain').mkdir();db=root/'.secondbrain/vault.fts5.db'
   with sqlite3.connect(db) as c:c.executescript('CREATE TABLE nodes(path TEXT,title TEXT,truth_state TEXT);CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
   r=self.run_cli(root,'--json');self.assertEqual(r.returncode,0);self.assertEqual(json.loads(r.stdout),{'errors':[],'warnings':[]})
   with sqlite3.connect(db) as c:
    c.executemany('INSERT INTO nodes VALUES(?,?,?)',[('brain/a.md','A','active'),('brain/b.md','B','active')]);c.executemany('INSERT INTO edges VALUES(?,?,?)',[('brain/a.md','brain/b.md','supersedes'),('brain/b.md','brain/a.md','supersedes')])
   r=self.run_cli(root,'--json');self.assertEqual(r.returncode,2);self.assertTrue(any('cycle' in x.lower() for x in json.loads(r.stdout)['errors']));self.assertNotIn('incomplete',r.stdout)

if __name__=='__main__':unittest.main()
