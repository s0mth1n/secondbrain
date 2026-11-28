"""Reject invalid result limits before search can build a derived index."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'

class SearchLimitTests(unittest.TestCase):
    def search(self,root,*args):
        return subprocess.run(['bash',str(EXEC/'search-fts.sh'),'--query','limitprobetoken','--format','json',*args],env=dict(os.environ,SECOND_BRAIN_DIR=str(root)),capture_output=True,text=True,timeout=10)

    def test_invalid_limit_does_not_create_index(self):
        for flags in [('--limit','-1'),('--limit','-9'),('--limit','abc'),('--limit','1.5'),('--limit','9223372036854775808'),('--limit',''),('--limit',)]:
            with self.subTest(flags=flags),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);(root/'brain').mkdir();(root/'brain/a.md').write_text('limitprobetoken')
                r=self.search(root,*flags)
                self.assertEqual(r.returncode,2,r.stdout+r.stderr)
                self.assertIn('limit',r.stderr.lower());self.assertNotIn('Traceback',r.stderr)
                self.assertFalse((root/'.secondbrain').exists(),r.stderr)

    def test_invalid_existing_index_unchanged_and_valid_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'brain').mkdir()
            for n in range(4):(root/f'brain/n{n}.md').write_text('limitprobetoken')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes();mtime=db.stat().st_mtime_ns
            for value in ['-1','abc','1.5']:
                r=self.search(root,'--limit',value);self.assertEqual(r.returncode,2,r.stderr)
                self.assertEqual(db.read_bytes(),before);self.assertEqual(db.stat().st_mtime_ns,mtime)
            for value,count in [('0',0),('1',1),('+02',2),(' 2 ',2),('10',4)]:
                r=self.search(root,'--limit',value);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(len(json.loads(r.stdout)),count)
            self.assertEqual(db.read_bytes(),before)

    def test_multi_term_relaxed_limit_int64_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'brain').mkdir()
            for n,body in enumerate(['limitprobetoken secondtoken','limitprobetoken','secondtoken']):
                (root/f'brain/n{n}.md').write_text(body)
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes();mtime=db.stat().st_mtime_ns
            for query in ['limitprobetoken secondtoken','limitprobetoken absenttoken']:
                outputs=[]
                for limit in ['100','3074457345618258602','3074457345618258603','9223372036854775807']:
                    with self.subTest(query=query,limit=limit):
                        r=subprocess.run(['bash',str(EXEC/'search-fts.sh'),'--query',query,'--format','json','--limit',limit],env=dict(os.environ,SECOND_BRAIN_DIR=tmp),capture_output=True,text=True,timeout=10)
                        self.assertEqual(r.returncode,0,r.stderr)
                        outputs.append(json.loads(r.stdout))
                for output in outputs[1:]:self.assertEqual(output,outputs[0])
            self.assertEqual(db.read_bytes(),before);self.assertEqual(db.stat().st_mtime_ns,mtime)

if __name__=='__main__':unittest.main()
