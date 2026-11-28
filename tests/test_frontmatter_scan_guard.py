"""Incomplete discovery refuses before any frontmatter changes."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

SCRIPT = Path(os.environ.get('FIX_FRONTMATTER_SCRIPT', str(Path(__file__).resolve().parents[1] / 'execution/fix-frontmatter.sh')))

class FrontmatterScanGuardTests(unittest.TestCase):
    def test_failed_partial_find_refuses_before_writes_and_cleans_list(self):
        for dry in (False, True):
            with self.subTest(dry=dry), tempfile.TemporaryDirectory() as tmp:
                r=Path(tmp); brain=r/'brain'; brain.mkdir(); note=brain/'a.md'; note.write_bytes(b'Body\n')
                binary=r/'bin'; binary.mkdir(); scratch=r/'scratch'; scratch.mkdir()
                stub=binary/'find'; stub.write_text('#!/bin/bash\nprintf "%s\\0" "$1/a.md"\necho synthetic-find-failure >&2\nexit 7\n'); stub.chmod(0o755)
                env=dict(os.environ, PATH=str(binary)+os.pathsep+os.environ['PATH'], TMPDIR=str(scratch))
                x=subprocess.run(['bash',str(SCRIPT),str(brain),*(['--dry-run'] if dry else [])],env=env,capture_output=True,text=True,timeout=5)
                self.assertEqual(x.returncode,2,x.stderr); self.assertEqual(x.stdout,''); self.assertIn('scan incomplete',x.stderr); self.assertIn('synthetic-find-failure',x.stderr)
                self.assertEqual(note.read_bytes(),b'Body\n'); self.assertEqual(list(scratch.iterdir()),[])

    @unittest.skipIf(os.geteuid()==0, 'permission control requires non-root')
    def test_actual_unreadable_root_and_subtree_refuse_before_edits(self):
        for subtree in (False,True):
            for dry in (False,True):
                with self.subTest(subtree=subtree,dry=dry), tempfile.TemporaryDirectory() as tmp:
                    r=Path(tmp); brain=r/'brain'; brain.mkdir(); note=brain/'a.md'; note.write_bytes(b'Body\n')
                    denied=brain/'denied' if subtree else brain
                    if subtree: denied.mkdir()
                    scratch=r/'scratch'; scratch.mkdir(); denied.chmod(0)
                    try:
                        x=subprocess.run(['bash',str(SCRIPT),str(brain),*(['--dry-run'] if dry else [])],env=dict(os.environ,TMPDIR=str(scratch)),capture_output=True,text=True,timeout=5)
                    finally: denied.chmod(0o700)
                    self.assertEqual(x.returncode,2,x.stderr); self.assertEqual(x.stdout,''); self.assertIn('scan incomplete',x.stderr); self.assertIn('Permission denied',x.stderr)
                    self.assertEqual(note.read_bytes(),b'Body\n'); self.assertEqual(list(scratch.iterdir()),[])

    def test_successful_newline_path_scan_and_dry_run_cleanup(self):
        for dry in (False,True):
            with self.subTest(dry=dry), tempfile.TemporaryDirectory() as tmp:
                r=Path(tmp); brain=r/'brain'; brain.mkdir(); folder=brain/'line\ncafé'; folder.mkdir(); note=folder/'note.md'; note.write_bytes(b'Body\n')
                readme=brain/'README.md'; readme.write_bytes(b'Readme\n'); other=brain/'other.txt'; other.write_bytes(b'Other\n'); scratch=r/'scratch'; scratch.mkdir()
                x=subprocess.run(['bash',str(SCRIPT),str(brain),*(['--dry-run'] if dry else [])],env=dict(os.environ,TMPDIR=str(scratch)),capture_output=True,text=True,timeout=5)
                self.assertEqual(x.returncode,0,x.stderr); self.assertIn('1 fixed',x.stdout); self.assertEqual(list(scratch.iterdir()),[])
                if dry: self.assertEqual(note.read_bytes(),b'Body\n')
                else: self.assertTrue(note.read_bytes().startswith(b'---\n')); self.assertTrue(note.read_bytes().endswith(b'Body\n'))
                self.assertEqual(readme.read_bytes(),b'Readme\n'); self.assertEqual(other.read_bytes(),b'Other\n')

if __name__=='__main__': unittest.main()
