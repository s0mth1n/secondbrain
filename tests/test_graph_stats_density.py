"""Directed graph density counts resolved unique non-self endpoint pairs."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'

class GraphStatsDensityTests(unittest.TestCase):
    def stats(self,paths,edges):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name);side=root/'.secondbrain';side.mkdir();db=side/'vault.fts5.db'
        with sqlite3.connect(db) as c:
            c.executescript('CREATE TABLE nodes(path TEXT,title TEXT,type TEXT,plane TEXT);CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
            c.executemany('INSERT INTO nodes VALUES(?,?,?,?)',[(p,p,'note','institutional') for p in paths]);c.executemany('INSERT INTO edges VALUES(?,?,?)',edges)
        before=db.read_bytes();r=subprocess.run([sys.executable,str(EXEC/'graph-stats.py'),'--json'],env=dict(os.environ,SECOND_BRAIN_DIR=tmp.name),capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(db.read_bytes(),before);return json.loads(r.stdout)

    def test_parallel_self_and_unresolved_edges_do_not_inflate_density(self):
        edges=[('a.md','b.md','references'),('a.md','b.md','derived_from'),('a.md','a.md','references'),('b.md','missing.md','references'),('absent.md','a.md','references')]
        s=self.stats(['a.md','b.md'],edges)
        self.assertEqual(s['density'],0.5);self.assertEqual(s['density_edge_count'],1)
        self.assertEqual(s['total_edges'],5);self.assertEqual(len(s['unresolved_edges']),2)
        self.assertEqual(s['predicates'],{'references':4,'derived_from':1})

    def test_simple_directed_controls_and_small_graphs(self):
        for paths,edges,density,count in [([],[],0,0),(['a.md'],[('a.md','a.md','references')],0,0),(['a.md','b.md'],[('a.md','b.md','references'),('b.md','a.md','references')],1,2),(['a.md','b.md','c.md'],[('a.md','b.md','references')],0.1667,1)]:
            with self.subTest(paths=paths,edges=edges):
                s=self.stats(paths,edges);self.assertEqual(s['density'],density);self.assertEqual(s['density_edge_count'],count)

    def test_real_indexer_parallel_predicates_and_self_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain';d.mkdir()
            (d/'a.md').write_text('---\ntitle: Alpha\nlinks:\n  - target: b\n    rel: references\n  - target: b\n    rel: derived_from\n  - target: a\n    rel: references\n---\nEvidence')
            (d/'b.md').write_text('---\ntitle: Beta\n---\nEvidence')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes();env=dict(os.environ,SECOND_BRAIN_DIR=tmp)
            r=subprocess.run([sys.executable,str(EXEC/'graph-stats.py'),'--json'],env=env,capture_output=True,text=True,check=True);s=json.loads(r.stdout)
            self.assertEqual(s['total_nodes'],2);self.assertEqual(s['total_edges'],3);self.assertEqual(s['density'],0.5);self.assertEqual(s['density_edge_count'],1)
            r=subprocess.run([sys.executable,str(EXEC/'graph-stats.py')],env=env,capture_output=True,text=True,check=True)
            self.assertIn('Graph Density:   0.5000 (1 resolved unique non-self directed pairs)',r.stdout)
            self.assertEqual(db.read_bytes(),before)

if __name__=='__main__':unittest.main()
