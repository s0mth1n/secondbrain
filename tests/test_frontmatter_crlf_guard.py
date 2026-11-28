"""CRLF opening metadata is unsupported, not absent."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

SCRIPT=Path(os.environ.get('FIX_FRONTMATTER_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/fix-frontmatter.sh')))

class FrontmatterCrlfGuardTests(unittest.TestCase):
    def test_crlf_opening_fences_refuse_without_changing_bytes(self):
        for before in (b'---\r\ntitle: Curated\r\ntags: [chosen]\r\n---\r\nBody\r\n',b'---\r\ntitle: Mixed\n---\nBody',b'---\r\n',b'---\r'):
            for dry in (False,True):
                with self.subTest(before=before,dry=dry),tempfile.TemporaryDirectory() as tmp:
                    r=Path(tmp);p=r/'curated.md';p.write_bytes(before);scratch=r/'tmp';scratch.mkdir()
                    x=subprocess.run(['bash',str(SCRIPT),str(p),*(['--dry-run'] if dry else [])],env=dict(os.environ,TMPDIR=str(scratch)),capture_output=True,text=True,timeout=5)
                    self.assertEqual(x.returncode,2,x.stderr);self.assertEqual(x.stdout,'');self.assertIn('Unsupported CRLF frontmatter opening fence',x.stderr);self.assertEqual(p.read_bytes(),before);self.assertEqual(list(scratch.iterdir()),[])

    def test_plain_crlf_and_lf_fence_controls(self):
        for before,skip in [(b'Plain\r\nBody\r\n',False),(b'----\r\nBody\r\n',False),(b'--- extra\r\nBody',False),(b'---\ntitle: Curated\n---\nBody\r\n',True),(b'---',True)]:
            for dry in (False,True):
                with self.subTest(before=before,dry=dry),tempfile.TemporaryDirectory() as tmp:
                    p=Path(tmp)/'note.md';p.write_bytes(before);x=subprocess.run(['bash',str(SCRIPT),str(p),*(['--dry-run'] if dry else [])],capture_output=True,text=True,timeout=5)
                    self.assertEqual(x.returncode,0,x.stderr)
                    if skip or dry:self.assertEqual(p.read_bytes(),before)
                    else:self.assertTrue(p.read_bytes().startswith(b'---\n'));self.assertTrue(p.read_bytes().endswith(before))
                    self.assertIn('1 already' if skip else '1 fixed',x.stdout)

if __name__=='__main__':unittest.main()
