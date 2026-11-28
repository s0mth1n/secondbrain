"""CI orphan scanning refuses FIFO sources without reaching later unsafe readers."""
from pathlib import Path
import os,subprocess,tempfile,unittest
E=Path(__file__).resolve().parents[1]/'execution'
class CiOrphanSpecialTests(unittest.TestCase):
 def test_fifo_and_linked_fifo_refuse_with_honest_early_summary(self):
  for scope,linked in [('brain',False),('context',False),('brain',True)]:
   with self.subTest(scope=scope,linked=linked),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);(root/'brain').mkdir();(root/'context').mkdir();p=root/scope/'blocked.md'
    if linked:os.mkfifo(root/'pipe');p.symlink_to(root/'pipe')
    else:os.mkfifo(p)
    before=os.lstat(p);r=subprocess.run(['bash',str(E/'ci-validate.sh')],env=dict(os.environ,SECOND_BRAIN_DIR=tmp),capture_output=True,text=True,timeout=8)
    self.assertEqual(r.returncode,2,r.stdout+r.stderr);self.assertIn('Orphan detection incomplete (exit 2); remaining checks NOT run',r.stdout);self.assertIn('=== Summary ===',r.stdout);self.assertIn('[FAIL] Validation incomplete',r.stdout);self.assertNotIn('3. Stale',r.stdout);self.assertIn('non-regular Markdown source',r.stderr);self.assertEqual((os.lstat(p).st_ino,os.lstat(p).st_mode),(before.st_ino,before.st_mode))
if __name__=='__main__':unittest.main()
