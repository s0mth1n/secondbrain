"""Suggestion source title follows indexed top-level title and basename fallback."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(EXEC))
spec=importlib.util.spec_from_file_location('suggest_title',EXEC/'suggest-links.py')
suggest=importlib.util.module_from_spec(spec);spec.loader.exec_module(suggest)
import indexer


class SuggestCompleteTitleTests(unittest.TestCase):
    def test_real_apostrophe_title_discovers_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
            source=d/'source.md';source.write_text('---\ntitle: "A\'s Quartz plan"\n---\nSource')
            (d/'target.md').write_text('---\ntitle: Quartz evidence\n---\nRecorded')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes();conn=sqlite3.connect(db)
            try:
                rows=suggest.suggest_for_note(conn,str(source),tmp)
                self.assertEqual([r['path'] for r in rows],['brain/notes/target.md'])
            finally:conn.close()
            self.assertEqual(db.read_bytes(),before)

    def test_actual_query_matches_indexed_title_contract(self):
        import re
        class QueryConnection:
            def create_function(self,*args):pass
            def execute(self,sql,params):self.query=params[0];return self
            def fetchall(self):return []
        cases=['title: "A\'s Quartz plan"', "title: 'A \"Quartz\" plan'", 'title: Plain quartz',
               'title: First\ntitle: Final quartz', 'title:', '  title: Nested ignored',
               'title: ', 'title: "Quoted quartz"', 'title: quartz # scalar comment']
        for fm in cases:
            with self.subTest(fm=fm),tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/'fallback-quartz.md';raw='---\n'+fm+'\n---\nBody';p.write_text(raw)
                title=indexer.parse_note_metadata(raw,'fallback-quartz.md')[0]
                tokens=[w.lower() for w in re.findall(r'\b[a-zA-Z]{3,}\b',title) if w.lower() not in {'the','a','an','and','or','for','with','in','on','of','to','ui','fix'}]
                expected=' OR '.join('"'+t+'"' for t in dict.fromkeys(tokens[:6]))
                c=QueryConnection();suggest.suggest_for_note(c,str(p),tmp)
                self.assertEqual(getattr(c,'query',''),expected)


if __name__=='__main__':unittest.main()
