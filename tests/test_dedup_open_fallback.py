"""An unreadable derived index does not block canonical hard checks."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('open_dedup',EXEC/'dedup.py')
dedup=importlib.util.module_from_spec(spec);spec.loader.exec_module(dedup)

class DedupOpenFallbackTests(unittest.TestCase):
    def test_unreadable_index_uses_canonical_without_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'brain').mkdir();(root/'brain/entry.md').write_text('---\ntitle: Quartz Title\n---\nEvidence')
            side=root/'.secondbrain';side.mkdir();db=side/'vault.fts5.db'
            with sqlite3.connect(db) as c:c.execute('CREATE TABLE nodes(path TEXT,title TEXT)')
            before=db.read_bytes();db.chmod(0)
            try:
                result=dedup.find_duplicates('Quartz Title',db_path=str(db),vault=tmp)
                self.assertEqual([r['path'] for r in result['hard']],['brain/entry.md']);self.assertEqual(result['similar'],[])
                r=subprocess.run([sys.executable,str(EXEC/'dedup.py'),'--vault',tmp,'--title','Quartz Title'],capture_output=True,text=True,timeout=5)
                self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout),result);self.assertEqual(r.stderr,'')
                with self.assertRaises(sqlite3.Error):dedup.find_duplicates('Quartz Title',db_path=str(db))
                self.assertEqual(db.stat().st_mode & 0o777,0)
            finally:db.chmod(0o600)
            self.assertEqual(db.read_bytes(),before)

    def test_unreadable_index_does_not_hide_canonical_scan_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);side=root/'.secondbrain';side.mkdir();db=side/'vault.fts5.db';db.touch();db.chmod(0)
            try:
                with self.assertRaisesRegex(ValueError,'could not scan'):
                    dedup.find_duplicates('Title',db_path=str(db),vault=str(root/'missing'))
            finally:db.chmod(0o600)

if __name__=='__main__':unittest.main()
