"""README exclusion is exact basename, not a suffix of useful note names."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC=Path(__file__).resolve().parents[1]/'execution'


class SearchReadmeBasenameTests(unittest.TestCase):
    def seed(self,root):
        (root/'brain').mkdir()
        for name in ['README.md','readme.md','ReadMe.md','myreadme.md','notreadme.md','source.md']:
            (root/'brain'/name).write_text('---\ntitle: '+name+'\ntruth_state: active\n---\nReadmeProbeToken\n')
        (root/'brain/dirreadme.md').mkdir();(root/'brain/dirreadme.md/note.md').write_text('---\ntitle: Child\n---\nReadmeProbeToken\n')
        result=subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',str(root)],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)

    def search(self,root,*args):
        result=subprocess.run(['bash',str(EXEC/'search-fts.sh'),'--query','ReadmeProbeToken','--format','json','--limit','50',*args],env=dict(os.environ,SECOND_BRAIN_DIR=str(root)),capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr);return json.loads(result.stdout)

    def test_direct_search_keeps_suffix_lookalikes_default_and_includes_explicit_readmes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.seed(root)
            expected={'brain/myreadme.md','brain/notreadme.md','brain/source.md','brain/dirreadme.md/note.md'}
            for args in [[],['--strict'],['--status','all']]:
                with self.subTest(args=args):self.assertEqual({r['path'] for r in self.search(root,*args)},expected)
            included=self.search(root,'--include-readmes');self.assertEqual(len(included),7)
            self.assertTrue({'brain/README.md','brain/readme.md','brain/ReadMe.md'}<={r['path'] for r in included})

    def test_graph_neighbors_apply_same_basename_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.seed(root)
            db=root/'.secondbrain/vault.fts5.db'
            with sqlite3.connect(db) as conn:
                # Only source matches query; other rows enter through graph.
                conn.execute("UPDATE vault SET content='GraphOnlyNeighbor' WHERE path!='brain/source.md'")
                conn.execute('DELETE FROM edges')
                for path in ['brain/README.md','brain/readme.md','brain/ReadMe.md','brain/myreadme.md','brain/notreadme.md']:
                    conn.execute('INSERT INTO edges(source_path,target_path,rel) VALUES(?,?,?)',('brain/source.md',path,'related'))
            result=self.search(root,'--hops','1')
            self.assertEqual({r['path'] for r in result},{'brain/source.md','brain/myreadme.md','brain/notreadme.md'})
            self.assertTrue(all(r['hop']==1 for r in result if r['path']!='brain/source.md'))
            included=self.search(root,'--hops','1','--include-readmes');self.assertEqual(len(included),6)


if __name__=='__main__':unittest.main()
