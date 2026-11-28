"""An unusable derived node table cannot prove there are no hard duplicates."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('index_dedup',EXEC/'dedup.py')
dedup=importlib.util.module_from_spec(spec);spec.loader.exec_module(dedup)

class DedupIndexFallbackTests(unittest.TestCase):
    def test_unusable_nodes_scan_canonical_without_repair(self):
        for shape in ['corrupt','empty','history','badcolumns']:
            with self.subTest(shape=shape),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain';d.mkdir();(d/'entry.md').write_text('---\ntitle: Quartz Title\n---\nEvidence')
                side=root/'.secondbrain';side.mkdir();db=side/'vault.fts5.db'
                if shape=='corrupt':db.write_bytes(b'not sqlite')
                else:
                    with sqlite3.connect(db) as c:
                        if shape=='history':c.execute('CREATE TABLE revisions(value TEXT)');c.execute("INSERT INTO revisions VALUES('keep')")
                        if shape=='badcolumns':c.execute('CREATE TABLE nodes(other TEXT)')
                before=db.read_bytes()
                result=dedup.find_duplicates('Quartz Title',db_path=str(db),vault=tmp)
                self.assertEqual([r['path'] for r in result['hard']],['brain/entry.md']);self.assertEqual(result['similar'],[])
                r=subprocess.run([sys.executable,str(EXEC/'dedup.py'),'--vault',tmp,'--title','Quartz Title'],capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout),result)
                self.assertEqual(db.read_bytes(),before)
                with self.assertRaises(sqlite3.Error):dedup.find_duplicates('Quartz Title',db_path=str(db))

if __name__=='__main__':unittest.main()
