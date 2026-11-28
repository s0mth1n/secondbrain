"""A parser-supported escaped NUL tag cannot abort otherwise useful suggestions."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(EXEC))
spec=importlib.util.spec_from_file_location('suggest_nul',EXEC/'suggest-links.py')
suggest=importlib.util.module_from_spec(spec);spec.loader.exec_module(suggest)


class SuggestNulTermsTests(unittest.TestCase):
    def test_real_index_nul_term_omitted_whole_valid_sibling_retained(self):
        for tags in (['alpha\x00beta'], ['\x00'], ['alpha\x00beta','quartz'], ['quartz']):
            with self.subTest(tags=tags),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
                source=d/'source.md';source.write_text('---\ntitle: x\ntags: '+json.dumps(tags)+'\n---\nSource')
                (d/'target.md').write_text('---\ntitle: y\n---\nquartz alpha beta')
                subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
                db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes();conn=sqlite3.connect(db)
                try:
                    rows=suggest.suggest_for_note(conn,str(source),tmp)
                    self.assertEqual([r['path'] for r in rows],['brain/notes/target.md'] if 'quartz' in tags else [])
                finally:conn.close()
                self.assertEqual(db.read_bytes(),before)

    def test_cap_stays_before_nul_omission_and_other_controls_keep_phrase(self):
        class Connection:
            def create_function(self,*args):pass
            def execute(self,sql,params):self.query=params[0];return self
            def fetchall(self):return []
        for tags in (['a\x00','b\x00','c\x00','d\x00','quartz'], ['alpha\nbeta','alpha\tbeta','alpha\rbeta']):
            with self.subTest(tags=tags),tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/'source.md';p.write_text('---\ntitle: x\ntags: '+json.dumps(tags)+'\n---\nSource');c=Connection()
                suggest.suggest_for_note(c,str(p),tmp)
                expected=' OR '.join('"'+t+'"' for t in tags[:4] if '\x00' not in t)
                self.assertEqual(getattr(c,'query',''),expected)


if __name__=='__main__':unittest.main()
