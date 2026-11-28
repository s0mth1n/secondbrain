"""Ineligible graph neighbors must not consume the candidate path window."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC=Path(__file__).resolve().parents[1]/'execution'


class GraphNeighborEligibilityTests(unittest.TestCase):
    def fixture(self,root,count=24,existing=False):
        (root/'brain/notes').mkdir(parents=True)
        (root/'brain/notes/source.md').write_text('---\ntitle: Graph Seed\ntags: [wanted]\n---\nGraphEligibilityToken\n')
        result=subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',str(root)],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        with sqlite3.connect(root/'.secondbrain/vault.fts5.db') as conn:
            for i in range(count):
                # Missing rows alone could previously exhaust the path window.
                path='brain/notes/000missing'+str(i)+'.md'
                conn.execute('INSERT INTO edges(source_path,target_path,rel) VALUES(?,?,?)',('brain/notes/source.md',path,'related'))
                if existing:conn.execute('INSERT INTO vault(path,title,content,truth_state,plane,tags) VALUES(?,?,?,?,?,?)',(path,path,'FilteredNeighbor','deprecated','institutional','other'))
            for path,state,plane,tags in [('brain/notes/eligible.md','active','institutional','wanted'),('brain/notes/deprecated.md','deprecated','institutional','wanted'),('brain/notes/README.md','active','institutional','wanted'),('docs/filtered.md','active','meta','wanted'),('brain/notes/wrongtag.md','active','institutional','other')]:
                conn.execute('INSERT INTO vault(path,title,content,truth_state,plane,tags) VALUES(?,?,?,?,?,?)',(path,path,'GraphEligibilityToken',state,plane,tags))
                conn.execute('INSERT INTO edges(source_path,target_path,rel) VALUES(?,?,?)',('brain/notes/source.md',path,'related'))
            # Neighbor content need not match seed query unless strict is used.
            conn.execute("UPDATE vault SET content='NeighborOnlyMarker' WHERE path!='brain/notes/source.md'")

    def search(self,root,*args):
        result=subprocess.run(['bash',str(EXEC/'search-fts.sh'),'--query','GraphEligibilityToken','--status','active','--hops','1','--limit','2','--format','json',*args],env=dict(os.environ,SECOND_BRAIN_DIR=str(root)),capture_output=True,text=True,timeout=8)
        self.assertEqual(result.returncode,0,result.stderr);return json.loads(result.stdout)

    def test_missing_and_filtered_neighbors_cannot_hide_eligible_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.fixture(root)
            paths={r['path'] for r in self.search(root,'--tag','wanted')}
            self.assertEqual(paths,{'brain/notes/source.md','brain/notes/eligible.md'})
            self.assertEqual({r['path'] for r in self.search(root,'--strict')},{'brain/notes/source.md'})
            included={r['path'] for r in self.search(root,'--status','all','--include-readmes','--tag','wanted')}
            self.assertIn('brain/notes/deprecated.md',included);self.assertIn('brain/notes/README.md',included)
            self.assertNotIn('docs/filtered.md',included)

    def test_existing_ineligible_neighbors_do_not_consume_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.fixture(root,existing=True)
            self.assertEqual({r['path'] for r in self.search(root,'--tag','wanted')},{'brain/notes/source.md','brain/notes/eligible.md'})

    def test_many_neighbors_use_bounded_bind_batches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.fixture(root,count=1100)
            self.assertIn('brain/notes/eligible.md',{r['path'] for r in self.search(root,'--tag','wanted')})


if __name__=='__main__':unittest.main()
