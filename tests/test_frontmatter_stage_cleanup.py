"""Clean the active staged note on ordinary failure without changing statuses."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPT=Path(os.environ.get('FIX_FRONTMATTER_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/fix-frontmatter.sh')))

class FrontmatterStageCleanupTests(unittest.TestCase):
    def test_body_read_and_move_failures_clean_stage_preserve_note_and_status(self):
        for failure,code in [('cat',74),('mv',75)]:
            with self.subTest(failure=failure),tempfile.TemporaryDirectory() as tmp:
                r=Path(tmp);note=r/'note.md';note.write_bytes(b'Body\n');binary=r/'bin';binary.mkdir();scratch=r/'tmp';scratch.mkdir()
                real=shutil.which(failure);stub=binary/failure
                if failure=='cat':body='#!/bin/bash\nif [[ "$#" == 0 ]]; then exec '+real+'; fi\necho synthetic-body-read-failure >&2\nexit 74\n'
                else:body='#!/bin/bash\necho synthetic-move-failure >&2\nexit 75\n'
                stub.write_text(body);stub.chmod(0o755)
                x=subprocess.run(['bash',str(SCRIPT),str(note)],env=dict(os.environ,PATH=str(binary)+os.pathsep+os.environ['PATH'],TMPDIR=str(scratch)),capture_output=True,text=True,timeout=5)
                self.assertEqual(x.returncode,code,x.stderr);self.assertEqual(x.stdout,'');self.assertIn('synthetic-',x.stderr);self.assertEqual(note.read_bytes(),b'Body\n');self.assertEqual(list(scratch.iterdir()),[])

    def test_success_skipped_and_dry_modes_clean_all_temp_files(self):
        for mode in ('success','skipped','dry'):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as tmp:
                r=Path(tmp);brain=r/'brain';brain.mkdir();scratch=r/'tmp';scratch.mkdir();before=b'---\ntitle: Curated\n---\nBody\n' if mode=='skipped' else b'Body\n'
                for name in ('a.md','b.md'):(brain/name).write_bytes(before)
                x=subprocess.run(['bash',str(SCRIPT),str(brain),*(['--dry-run'] if mode=='dry' else [])],env=dict(os.environ,TMPDIR=str(scratch)),capture_output=True,text=True,timeout=5)
                self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(list(scratch.iterdir()),[])
                for name in ('a.md','b.md'):
                    after=(brain/name).read_bytes()
                    if mode=='success':self.assertTrue(after.startswith(b'---\n'));self.assertTrue(after.endswith(before))
                    else:self.assertEqual(after,before)
                self.assertIn('2 already' if mode=='skipped' else '2 fixed',x.stdout)

if __name__=='__main__':unittest.main()
