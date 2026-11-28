"""Audit output, unlike the generic DFS helper, is independent of DB/hash order."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'

class ConflictsStableAuditTests(unittest.TestCase):
    def test_branching_cycle_and_contradictions_stable_across_rows_and_seeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);db=root/'test.db'
            edges=[('brain/a.md','brain/b.md','supersedes'),('brain/a.md','brain/c.md','supersedes'),('brain/b.md','brain/a.md','supersedes'),('brain/c.md','brain/a.md','supersedes'),('brain/c.md','brain/b.md','contradicts'),('brain/a.md','brain/c.md','contradicts'),('brain/b.md','brain/c.md','contradicts')]
            program='import sys,json;sys.path.insert(0,sys.argv[1]);import conflicts;print(json.dumps(conflicts.audit(sys.argv[2])))'
            outputs=[]
            for order in [edges,edges[::-1]]:
                with sqlite3.connect(db) as c:
                    c.executescript('DROP TABLE IF EXISTS nodes;DROP TABLE IF EXISTS edges;CREATE TABLE nodes(path TEXT,title TEXT,truth_state TEXT);CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
                    c.executemany('INSERT INTO nodes VALUES(?,?,?)',[(f'brain/{n}.md',n,'active') for n in 'abc']);c.executemany('INSERT INTO edges VALUES(?,?,?)',order)
                before=db.read_bytes()
                for seed in ['0','1','2','3','19','77']:
                    r=subprocess.run([sys.executable,'-c',program,str(EXEC),str(db)],env=dict(os.environ,PYTHONHASHSEED=seed),capture_output=True,text=True,check=True)
                    output=json.loads(r.stdout);self.assertEqual(len(output[0]),2);self.assertEqual(sum('unreconciled contradiction:' in w for w in output[1]),2);outputs.append(output)
                self.assertEqual(db.read_bytes(),before)
            self.assertTrue(all(o==outputs[0] for o in outputs),outputs)

    def test_real_indexer_cli_json_and_text_seed_stable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain';d.mkdir()
            for name,targets in [('a',['b','c']),('b',['a']),('c',['a'])]:
                (d/f'{name}.md').write_text('---\ntitle: '+name+'\nlinks:\n'+''.join('  - target: '+t+'\n    rel: supersedes\n' for t in targets)+'---\nEvidence')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes()
            for flags in [[],['--json']]:
                outputs=[]
                for seed in ['0','1','3','77']:
                    r=subprocess.run([sys.executable,str(EXEC/'conflicts.py'),'--vault',tmp,*flags],env=dict(os.environ,PYTHONHASHSEED=seed),capture_output=True,text=True)
                    self.assertEqual(r.returncode,2,r.stderr);self.assertEqual(r.stderr,'');outputs.append(r.stdout)
                self.assertTrue(all(o==outputs[0] for o in outputs))
            self.assertEqual(db.read_bytes(),before)

if __name__=='__main__':unittest.main()
