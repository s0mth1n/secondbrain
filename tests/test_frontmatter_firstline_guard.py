"""First-line failures must not classify curated metadata as absent."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPT=Path(os.environ.get('FIX_FRONTMATTER_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/fix-frontmatter.sh')))

class FrontmatterFirstlineGuardTests(unittest.TestCase):
    def test_head_and_grep_failures_refuse_affected_note_and_clean_temps(self):
        for tool in ('head','grep'):
            for dry in (False,True):
                with self.subTest(tool=tool,dry=dry),tempfile.TemporaryDirectory() as tmp:
                    r=Path(tmp);note=r/'note.md';before=b'---\ntitle: Original\ntags: [curated]\n---\nBody\n';note.write_bytes(before)
                    binary=r/'bin';binary.mkdir();scratch=r/'tmp';scratch.mkdir();real=shutil.which(tool)
                    stub=binary/tool
                    if tool=='head':body='#!/bin/bash\nprintf "%s\\n" "---"\necho synthetic-head-failure >&2\nexit 74\n'
                    else:body='#!/bin/bash\nif [[ "$1" == -q ]]; then echo synthetic-grep-failure >&2; exit 2; fi\nexec '+real+' "$@"\n'
                    stub.write_text(body);stub.chmod(0o755)
                    x=subprocess.run(['bash',str(SCRIPT),str(note),*(['--dry-run'] if dry else [])],env=dict(os.environ,PATH=str(binary)+os.pathsep+os.environ['PATH'],TMPDIR=str(scratch)),capture_output=True,text=True,timeout=5)
                    self.assertEqual(x.returncode,2,x.stderr);self.assertEqual(x.stdout,'');self.assertIn('first-line',x.stderr);self.assertIn('synthetic-'+tool+'-failure',x.stderr);self.assertEqual(note.read_bytes(),before);self.assertEqual(list(scratch.iterdir()),[])

    def test_plain_empty_fence_crlf_and_nul_controls(self):
        for before,skip in [(b'Body\n',False),(b'',False),(b'---\ntitle: Original\n---\nBody\n',True),(b'---',True),(b'prefix\x00---\nBody\n',True),(b'prefix\x00text\nBody\n',False)]:
            for dry in (False,True):
                with self.subTest(before=before,dry=dry),tempfile.TemporaryDirectory() as tmp:
                    r=Path(tmp);note=r/'note.md';note.write_bytes(before);scratch=r/'tmp';scratch.mkdir()
                    x=subprocess.run(['bash',str(SCRIPT),str(note),*(['--dry-run'] if dry else [])],env=dict(os.environ,TMPDIR=str(scratch)),capture_output=True,text=True,timeout=5)
                    self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(list(scratch.iterdir()),[])
                    if skip or dry:self.assertEqual(note.read_bytes(),before)
                    else:self.assertTrue(note.read_bytes().startswith(b'---\n'));self.assertTrue(note.read_bytes().endswith(before))
                    self.assertIn('1 already' if skip else '1 fixed',x.stdout)

if __name__=='__main__':unittest.main()
