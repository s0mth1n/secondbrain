"""No GNU chmod syntax is needed for source mode copying."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPT=Path(os.environ.get('FIX_FRONTMATTER_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/fix-frontmatter.sh')))

class FrontmatterPortableModeTests(unittest.TestCase):
    def test_non_gnu_chmod_is_not_called(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);p=r/'note.md';p.write_bytes(b'Body\n');p.chmod(0o640);binary=r/'bin';binary.mkdir();stub=binary/'chmod';stub.write_text('#!/bin/bash\necho unsupported-reference-option >&2\nexit 64\n');stub.chmod(0o755)
            x=subprocess.run(['bash',str(SCRIPT),str(p)],env=dict(os.environ,PATH=str(binary)+os.pathsep+os.environ['PATH']),capture_output=True,text=True,timeout=5)
            self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(p.stat().st_mode&0o777,0o640);self.assertTrue(p.read_bytes().endswith(b'Body\n'));self.assertNotIn('unsupported-reference-option',x.stderr)

    def test_python_unavailable_or_stat_chmod_error_refuses_before_rename(self):
        for failure in ('unavailable','stat','chmod'):
            with self.subTest(failure=failure),tempfile.TemporaryDirectory() as tmp:
                r=Path(tmp);p=r/'note.md';p.write_bytes(b'Body\n');p.chmod(0o640);inode=p.stat().st_ino;scratch=r/'scratch';scratch.mkdir();binary=r/'bin';binary.mkdir();stub=binary/'python3'
                if failure=='unavailable':stub.write_text('#!/bin/bash\necho synthetic-python-unavailable >&2\nexit 127\n')
                else:
                    stub.write_text('#!'+shutil.which('python3')+'\nimport os,sys\ndef fail(*a,**kw):raise OSError("synthetic-'+failure+'-failure")\nos.'+failure+'=fail\nsys.argv=sys.argv[1:]\nexec(sys.stdin.read())\n')
                stub.chmod(0o755)
                x=subprocess.run(['bash',str(SCRIPT),str(p)],env=dict(os.environ,TMPDIR=str(scratch),PATH=str(binary)+os.pathsep+os.environ['PATH']),capture_output=True,text=True,timeout=5)
                self.assertEqual(x.returncode,2,x.stderr);self.assertIn('source mode copy failed',x.stderr);self.assertNotIn('Fixed:',x.stdout);self.assertNotIn('fixed,',x.stdout);self.assertEqual(p.read_bytes(),b'Body\n');self.assertEqual(p.stat().st_mode&0o777,0o640);self.assertEqual(p.stat().st_ino,inode);self.assertFalse(list(scratch.iterdir()))

if __name__=='__main__':unittest.main()
