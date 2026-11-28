"""Control characters in names must not break recent-note listing."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
SCRIPT=Path(__file__).resolve().parents[1]/'execution/recent_memory.sh'

class RecentMemoryPathTests(unittest.TestCase):
    def test_controls_order_count_exclusions_readonly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);names=['newline\nnote.md','tab\tnote.md','escape\x1bnote.md','back\\slash.md','normal space.md']
            for i,n in enumerate(names):
                p=root/n;p.write_text('note');os.utime(p,(1700000000+i*60,)*2)
            for dirname in ['.tmp','.git']:
                d=root/dirname;d.mkdir();(d/'hidden.md').write_text('hidden')
            (root/'linked.md').symlink_to(root/names[0]);(root/'plain.txt').write_text('text')
            before={p.name:(p.read_bytes(),p.stat().st_mtime_ns) for p in root.iterdir() if p.is_file()}
            env=dict(os.environ,SECOND_BRAIN_DIR=tmp)
            r=subprocess.run(['bash',str(SCRIPT),'99'],env=env,text=True,capture_output=True)
            self.assertEqual(r.returncode,0,r.stderr);lines=r.stdout.splitlines();self.assertEqual(len(lines),5)
            for line,name in zip(lines,reversed(names)):
                escaped=name.replace('\\','\\\\').replace('\n','\\n').replace('\t','\\t').replace('\x1b','\\x1b')
                self.assertTrue(line.endswith('./'+escaped),(line,escaped))
            r2=subprocess.run(['bash',str(SCRIPT),'2'],env=env,text=True,capture_output=True);self.assertEqual(r2.returncode,0);self.assertEqual(r2.stdout.splitlines(),lines[:2])
            after={p.name:(p.read_bytes(),p.stat().st_mtime_ns) for p in root.iterdir() if p.is_file()};self.assertEqual(after,before)

if __name__=='__main__':unittest.main()
