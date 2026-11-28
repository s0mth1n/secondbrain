"""A failed filename-date query must not silently become today's date."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest
import yaml

SCRIPT=Path(os.environ.get('FIX_FRONTMATTER_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/fix-frontmatter.sh')))

class FrontmatterDateGuardTests(unittest.TestCase):
    def test_extraction_errors_refuse_before_affected_note_change(self):
        for status in (2,3,126):
            for dry in (False,True):
                with self.subTest(status=status,dry=dry),tempfile.TemporaryDirectory() as tmp:
                    r=Path(tmp);p=r/'2020-01-02-note.md';p.write_bytes(b'Body\n');binary=r/'bin';binary.mkdir();scratch=r/'tmp';scratch.mkdir()
                    stub=binary/'grep';stub.write_text('#!/bin/bash\nif [[ "$1" == -oE ]]; then echo synthetic-date-grep-failure >&2; exit '+str(status)+'; fi\nexec '+shutil.which('grep')+' "$@"\n');stub.chmod(0o755)
                    x=subprocess.run(['bash',str(SCRIPT),str(p),*(['--dry-run'] if dry else [])],env=dict(os.environ,PATH=str(binary)+os.pathsep+os.environ['PATH'],TMPDIR=str(scratch)),capture_output=True,text=True,timeout=5)
                    self.assertEqual(x.returncode,2,x.stderr);self.assertEqual(x.stdout,'');self.assertIn('filename-date extraction failed',x.stderr);self.assertIn('synthetic-date-grep-failure',x.stderr);self.assertEqual(p.read_bytes(),b'Body\n');self.assertEqual(list(scratch.iterdir()),[])

    def test_dated_and_undated_fallback_controls(self):
        for stem,expected in [('2020-01-02-note','2020-01-02'),('ordinary-note','2041-03-04'),('-n','2041-03-04'),('9999-99-99-note','9999-99-99')]:
            with self.subTest(stem=stem),tempfile.TemporaryDirectory() as tmp:
                r=Path(tmp);p=r/(stem+'.md');p.write_bytes(b'Body\n');binary=r/'bin';binary.mkdir();scratch=r/'tmp';scratch.mkdir();marker=r/'date-called'
                stub=binary/'date';stub.write_text('#!/bin/bash\nprintf called >> '+str(marker)+'\nprintf "%s\\n" 2041-03-04\n');stub.chmod(0o755)
                env=dict(os.environ,PATH=str(binary)+os.pathsep+os.environ['PATH'],TMPDIR=str(scratch))
                x=subprocess.run(['bash',str(SCRIPT),str(p),'--dry-run'],env=env,capture_output=True,text=True,timeout=5);self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(p.read_bytes(),b'Body\n')
                x=subprocess.run(['bash',str(SCRIPT),str(p)],env=env,capture_output=True,text=True,timeout=5);self.assertEqual(x.returncode,0,x.stderr)
                raw=p.read_text();fm=yaml.load(raw.split('---',2)[1],Loader=yaml.BaseLoader);self.assertEqual(str(fm['date']),expected);self.assertEqual(fm['provenance']['valid_from'],expected);self.assertTrue(raw.endswith('---\n\nBody\n'));self.assertEqual(list(scratch.iterdir()),[])
                self.assertEqual(marker.exists(),not stem[0].isdigit())

if __name__=='__main__':unittest.main()
