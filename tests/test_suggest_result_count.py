"""Negative result counts must not become broad negative slices."""
import importlib.util
from pathlib import Path
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(EXEC))
spec=importlib.util.spec_from_file_location('suggest_counts',EXEC/'suggest-links.py')
suggest=importlib.util.module_from_spec(spec);spec.loader.exec_module(suggest)

class SuggestResultCountTests(unittest.TestCase):
    def test_negative_api_rejected_before_reading_source(self):
        conn=sqlite3.connect(':memory:')
        try:
            for count in [-1,-3,-100]:
                with self.subTest(count=count),self.assertRaisesRegex(ValueError,'nonnegative'):
                    suggest.suggest_for_note(conn,'does-not-exist.md','.',count)
        finally:conn.close()

    def test_cli_negative_refused_zero_and_positive_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
            for name in ['source','first','second','third']:(d/(name+'.md')).write_text('---\ntitle: Quartz '+name+'\n---\nEvidence')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            before={p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file()};env=dict(os.environ,SECOND_BRAIN_DIR=tmp)
            for extra in [[],['--auto-wire','--dry-run'],['--all'],['--all','--auto-wire','--dry-run']]:
                with self.subTest(extra=extra):
                    r=subprocess.run([sys.executable,str(EXEC/'suggest-links.py'),'source','--top-k','-1']+extra,env=env,text=True,capture_output=True)
                    self.assertEqual(r.returncode,2);self.assertIn('nonnegative',r.stderr);self.assertNotIn('Suggested Graph',r.stdout)
            conn=sqlite3.connect(root/'.secondbrain/vault.fts5.db')
            try:
                self.assertEqual(suggest.suggest_for_note(conn,str(d/'source.md'),tmp,None),suggest.suggest_for_note(conn,str(d/'source.md'),tmp,99))
                self.assertEqual(suggest.suggest_for_note(conn,str(d/'source.md'),tmp,0),[])
                for k,n in [(1,1),(2,2),(3,3),(99,3)]:self.assertEqual(len(suggest.suggest_for_note(conn,str(d/'source.md'),tmp,k)),n)
            finally:conn.close()
            for count in [0,1,2]:
                r=subprocess.run([sys.executable,str(EXEC/'suggest-links.py'),'source','--top-k',str(count)],env=env,text=True,capture_output=True)
                self.assertEqual(r.returncode,0);self.assertEqual(r.stdout.count('Title:'),count)
            after={p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file()};self.assertEqual(after,before)

if __name__=='__main__':unittest.main()
