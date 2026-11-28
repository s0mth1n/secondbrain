"""Equal-rank shortlist and shared-tag output must have stable ordering."""
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(EXEC))
spec=importlib.util.spec_from_file_location('suggest_stable',EXEC/'suggest-links.py')
suggest=importlib.util.module_from_spec(spec);spec.loader.exec_module(suggest)

class SuggestStableOrderTests(unittest.TestCase):
    def test_equal_rank_shortlist_independent_of_fts_rowids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
            source=d/'source.md';source.write_text('---\ntitle: Quartz source\n---\nEvidence')
            for n in range(40):(d/f'n{n:02}.md').write_text('---\ntitle: Quartz candidate\n---\nEvidence')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            db=root/'.secondbrain/vault.fts5.db'
            with sqlite3.connect(db) as conn:
                columns='path,title,tags,truth_state,stale_after,plane,content'
                rows=conn.execute('SELECT '+columns+' FROM vault ORDER BY path DESC').fetchall()
                conn.execute('DELETE FROM vault');conn.executemany('INSERT INTO vault('+columns+') VALUES(?,?,?,?,?,?,?)',rows);conn.commit()
                before=db.read_bytes();first=suggest.suggest_for_note(conn,str(source),tmp,None)
                expected=[f'brain/notes/n{n:02}.md' for n in range(30)]
                self.assertEqual([r['path'] for r in first],expected)
                self.assertEqual(db.read_bytes(),before)
                conn.execute('DELETE FROM vault');conn.executemany('INSERT INTO vault('+columns+') VALUES(?,?,?,?,?,?,?)',rows[::-1]);conn.commit()
                second=suggest.suggest_for_note(conn,str(source),tmp,None)
                self.assertEqual(first,second)
                for count in [0,1,5,30,99]:self.assertEqual(suggest.suggest_for_note(conn,str(source),tmp,count),first[:count])

    def test_shared_tags_sorted_across_hash_seeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
            for name in ['source','target']:(d/f'{name}.md').write_text('---\ntitle: Quartz candidate\ntags: [zebra, alpha, migration, quartz]\n---\nEvidence')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            program='import importlib.util,sqlite3,sys,json;sys.path.insert(0,sys.argv[1]);s=importlib.util.spec_from_file_location("s",sys.argv[1]+"/suggest-links.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);c=sqlite3.connect(sys.argv[2]+"/.secondbrain/vault.fts5.db");print(json.dumps(m.suggest_for_note(c,sys.argv[2]+"/brain/notes/source.md",sys.argv[2])))'
            outputs=[]
            for seed in ['1','2','3','77']:
                r=subprocess.run([sys.executable,'-c',program,str(EXEC),tmp],env=dict(os.environ,PYTHONHASHSEED=seed),capture_output=True,text=True,check=True)
                rows=json.loads(r.stdout);self.assertEqual(rows[0]['shared_tags'],['alpha','migration','quartz','zebra']);outputs.append(rows)
            self.assertTrue(all(rows==outputs[0] for rows in outputs))

if __name__=='__main__':unittest.main()
