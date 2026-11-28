"""Unindexed startup sources use the indexed reader's refusal boundaries."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'

class ContextFallbackSourceTests(unittest.TestCase):
    def test_unindexed_special_sources_skip_without_hang_or_leak(self):
        for kind in ['fifo','invalid-utf8','oversize','file-link','dir-link']:
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);v=root/'vault';d=v/'brain/notes';d.mkdir(parents=True);p=d/'aster.md'
                body='---\ntitle: Aster\nscope: aster\ntruth_state: active\n---\nOutsideMarker'
                if kind=='fifo':os.mkfifo(p)
                elif kind=='invalid-utf8':p.write_bytes(b'\xff')
                elif kind=='oversize':p.write_text(body+'x'*(1024*1024))
                else:
                    outside=root/'outside';outside.mkdir();(outside/'aster.md').write_text(body)
                    if kind=='file-link':p.symlink_to(outside/'aster.md')
                    else:d.rmdir();d.symlink_to(outside)
                code='import sys,json;sys.path.insert(0,sys.argv[1]);import context;print(json.dumps(context.get_scoped_knowledge("aster")))'
                try:r=subprocess.run([sys.executable,'-c',code,str(EXEC)],env={**os.environ,'SECOND_BRAIN_DIR':str(v)},capture_output=True,text=True,timeout=2)
                except subprocess.TimeoutExpired:self.fail('unindexed '+kind+' blocked startup')
                self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout),[[],[]]);self.assertFalse((v/'.secondbrain').exists())

if __name__=='__main__':unittest.main()
