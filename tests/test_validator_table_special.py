"""Table phase must not block opening a Markdown FIFO."""
from pathlib import Path
import os
import signal
import subprocess
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'

@unittest.skipUnless(hasattr(os,'mkfifo'),'POSIX FIFO required')
class ValidatorTableSpecialTests(unittest.TestCase):
 def run_bounded(self,root,*args):
  p=subprocess.Popen(['bash',str(E/'validate-wikilinks.sh'),*map(str,args)],env=dict(os.environ,SECOND_BRAIN_DIR=str(root)),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
  try:return p.communicate(timeout=5)+(p.returncode,)
  except subprocess.TimeoutExpired:
   os.killpg(p.pid,signal.SIGKILL);p.communicate();self.fail('validator blocked; owned process group killed')
 def test_fifo_without_links_refuses_summary_and_json(self):
  for fmt in ('--summary','--json'):
   with self.subTest(fmt=fmt),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);brain=root/'brain';brain.mkdir();fifo=brain/'pipe.md';os.mkfifo(fifo);before=fifo.lstat()
    out,err,rc=self.run_bounded(root,fmt)
    self.assertEqual(rc,2,err);self.assertEqual(out,'');self.assertIn('non-regular table scan source',err)
    self.assertEqual((fifo.lstat().st_ino,fifo.lstat().st_mode),(before.st_ino,before.st_mode))
 def test_regular_file_and_symlink_table_behavior_preserved(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);brain=root/'brain';brain.mkdir();note=brain/'a.md';note.write_text('| [[missing]] |');(brain/'link.md').symlink_to(note)
   out,err,rc=self.run_bounded(root,'--summary');self.assertEqual(rc,1,err);self.assertIn('Table-embedded:    2',out);self.assertEqual(note.read_text(),'| [[missing]] |')

if __name__=='__main__':unittest.main()
