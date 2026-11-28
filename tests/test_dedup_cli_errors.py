"""CLI domain errors are diagnostics, never success-shaped empty results."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'

class DedupCliErrorTests(unittest.TestCase):
    def test_source_refusals_clean_stderr_json_no_success_stdout(self):
        for kind in ['fifo','permission','dangling']:
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain';d.mkdir();p=d/'unreadable.md'
                if kind=='fifo':os.mkfifo(p)
                elif kind=='dangling':p.symlink_to(d/'missing')
                else:p.write_text('Evidence');p.chmod(0)
                before=os.lstat(p)
                r=subprocess.run([sys.executable,str(EXEC/'dedup.py'),'--vault',tmp,'--title','Quartz title'],capture_output=True,text=True,timeout=5)
                self.assertEqual(r.returncode,1);self.assertEqual(r.stdout,'');self.assertNotIn('Traceback',r.stderr)
                error=json.loads(r.stderr);self.assertEqual(set(error),{'error'});self.assertIn('unreadable.md',error['error'])
                self.assertFalse((root/'.secondbrain').exists());self.assertEqual(os.lstat(p).st_mode,before.st_mode)

    def test_cli_success_and_argparse_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'plain.md').write_text('Evidence')
            r=subprocess.run([sys.executable,str(EXEC/'dedup.py'),'--vault',tmp,'--title','plain'],capture_output=True,text=True)
            self.assertEqual(r.returncode,0);self.assertEqual(r.stderr,'');self.assertEqual(json.loads(r.stdout)['hard'][0]['path'],'plain.md')
            r=subprocess.run([sys.executable,str(EXEC/'dedup.py'),'--vault',tmp],capture_output=True,text=True)
            self.assertEqual(r.returncode,2);self.assertIn('required',r.stderr);self.assertEqual(r.stdout,'')

if __name__=='__main__':unittest.main()
