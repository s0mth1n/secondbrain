"""Generated frontmatter must not replace the source's ordinary mode with0600."""
from pathlib import Path
import os
import shutil
import stat
import subprocess
import tempfile
import unittest

SCRIPT=Path(os.environ.get('FIX_FRONTMATTER_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/fix-frontmatter.sh')))

class FrontmatterModeGuardTests(unittest.TestCase):
    def test_ordinary_source_modes_and_body_preserved(self):
        for mode in (0o600,0o640,0o644,0o755,0o400):
            for action in ('edit','dry','skip'):
                with self.subTest(mode=oct(mode),action=action),tempfile.TemporaryDirectory() as tmp:
                    r=Path(tmp);p=r/'note.md';before=b'---\ntitle: Curated\n---\nBody\n' if action=='skip' else b'Body\n';p.write_bytes(before);p.chmod(mode);scratch=r/'scratch';scratch.mkdir()
                    x=subprocess.run(['bash',str(SCRIPT),str(p),*(['--dry-run'] if action=='dry' else [])],env=dict(os.environ,TMPDIR=str(scratch)),capture_output=True,text=True,timeout=5)
                    self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(stat.S_IMODE(p.stat().st_mode),mode);after=p.read_bytes()
                    if action=='edit':self.assertTrue(after.startswith(b'---\n'));self.assertTrue(after.endswith(before));self.assertIn('1 fixed',x.stdout)
                    else:self.assertEqual(after,before)
                    self.assertFalse(list(scratch.iterdir()))

    def test_failed_mode_copy_preserves_source_and_cleans_stage(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);p=r/'note.md';p.write_bytes(b'Body\n');p.chmod(0o640);old_inode=p.stat().st_ino;scratch=r/'scratch';scratch.mkdir();binary=r/'bin';binary.mkdir();stub=binary/'python3';stub.write_text('#!/bin/bash\necho synthetic-mode-copy-failure >&2\nexit 75\n');stub.chmod(0o755)
            x=subprocess.run(['bash',str(SCRIPT),str(p)],env=dict(os.environ,TMPDIR=str(scratch),PATH=str(binary)+os.pathsep+os.environ['PATH']),capture_output=True,text=True,timeout=5)
            self.assertEqual(x.returncode,2,x.stderr);self.assertIn('source mode copy failed',x.stderr);self.assertNotIn('fixed',x.stdout);self.assertEqual(p.read_bytes(),b'Body\n');self.assertEqual(stat.S_IMODE(p.stat().st_mode),0o640);self.assertEqual(p.stat().st_ino,old_inode);self.assertFalse(list(scratch.iterdir()))

if __name__=='__main__':unittest.main()
