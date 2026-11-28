"""Do not hide BOM-prefixed metadata behind a generated block."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

SCRIPT=Path(os.environ.get('FIX_FRONTMATTER_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/fix-frontmatter.sh')))

class FrontmatterBomGuardTests(unittest.TestCase):
    def test_bom_exact_opening_fences_refuse_without_changes(self):
        for tail in (b'---\ntitle: Original\ntags: [curated]\n---\nBody\n',b'---\r\ntitle: Original\r\n---\r\nBody\r\n',b'---\n',b'---',b'---\r'):
            for dry in (False,True):
                with self.subTest(tail=tail,dry=dry),tempfile.TemporaryDirectory() as tmp:
                    r=Path(tmp);p=r/'note.md';before=b'\xef\xbb\xbf'+tail;p.write_bytes(before);scratch=r/'tmp';scratch.mkdir()
                    x=subprocess.run(['bash',str(SCRIPT),str(p),*(['--dry-run'] if dry else [])],env=dict(os.environ,TMPDIR=str(scratch)),capture_output=True,text=True,timeout=5)
                    self.assertEqual(x.returncode,2,x.stderr);self.assertEqual(x.stdout,'');self.assertIn('Unsupported BOM frontmatter opening fence',x.stderr);self.assertEqual(p.read_bytes(),before);self.assertEqual(list(scratch.iterdir()),[])

    def test_bom_prose_and_nonexact_fences_keep_legacy_behavior(self):
        for before,skip in [(b'\xef\xbb\xbfProse\nBody\n',False),(b'\xef\xbb\xbf----\nBody\n',False),(b'\xef\xbb\xbf--- extra\nBody',False),(b'---\ntitle: Original\n---\nBody',True),(b'Plain\nBody',False)]:
            for dry in (False,True):
                with self.subTest(before=before,dry=dry),tempfile.TemporaryDirectory() as tmp:
                    p=Path(tmp)/'note.md';p.write_bytes(before);x=subprocess.run(['bash',str(SCRIPT),str(p),*(['--dry-run'] if dry else [])],capture_output=True,text=True,timeout=5)
                    self.assertEqual(x.returncode,0,x.stderr)
                    if skip or dry:self.assertEqual(p.read_bytes(),before)
                    else:self.assertTrue(p.read_bytes().startswith(b'---\n'));self.assertTrue(p.read_bytes().endswith(before))
                    self.assertIn('1 already' if skip else '1 fixed',x.stdout)

if __name__=='__main__':unittest.main()
