"""Boot catalog ignores observed nonregular sources rather than opening streams."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
SCRIPT=Path(os.environ.get('COMPILE_INDEX_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/compile-index.py')))
class CompileIndexRegularSourcesTests(unittest.TestCase):
 def invoke(self,v,check=False):
  p=subprocess.Popen([sys.executable,str(SCRIPT),'--vault',str(v)]+(['--check'] if check else []),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
  try:
   out,err=p.communicate(timeout=3);return p.returncode,out,err
  finally:
   if p.poll() is None:os.killpg(p.pid,signal.SIGKILL);p.communicate()
 def test_nonregular_sources_skip_without_losing_regular_notes(self):
  with tempfile.TemporaryDirectory() as d:
   v=Path(d)/'vault';notes=v/'brain/notes';notes.mkdir(parents=True);regular=notes/'ordinary.md';regular.write_text('---\ntitle: Ordinary\n---\nbody\n');outside=Path(d)/'outside';outside.write_text('---\ntitle: Linked regular\n---\nbody\n');(notes/'live.md').symlink_to(outside);(notes/'dangling.md').symlink_to(Path(d)/'absent');(notes/'loop.md').symlink_to('loop.md');(notes/'directory.md').mkdir();(notes/'directory-link.md').symlink_to(notes/'directory.md',target_is_directory=True);os.mkfifo(notes/'fifo.md');(notes/'fifo-link.md').symlink_to(notes/'fifo.md');(notes/'device.md').symlink_to('/dev/null');(notes/'ignored.txt').write_text('Ignored');(v/'BOOT_INDEX.md').write_text('Sentinel\n')
   rc,out,err=self.invoke(v);self.assertEqual(rc,0,out+err);boot=(v/'BOOT_INDEX.md').read_text();self.assertIn('**Total Records**: 2',boot);self.assertIn('[[ordinary]]: Ordinary',boot);self.assertIn('[[live]]: Linked regular',boot)
   for x in ('dangling','loop','directory','directory-link','fifo','fifo-link','device','ignored'):self.assertNotIn('[['+x+']]',boot)
   self.assertEqual(self.invoke(v,True)[0],0);self.assertTrue((notes/'fifo.md').is_fifo());self.assertFalse((Path(d)/'absent').exists());self.assertEqual(regular.read_text(),'---\ntitle: Ordinary\n---\nbody\n');self.assertEqual(outside.read_text(),'---\ntitle: Linked regular\n---\nbody\n')
 def test_all_skipped_sources_produce_empty_catalog_and_check_is_nonmutating(self):
  with tempfile.TemporaryDirectory() as d:
   v=Path(d);notes=v/'brain/notes';notes.mkdir(parents=True);os.mkfifo(notes/'fifo.md');boot=v/'BOOT_INDEX.md';boot.write_text('Sentinel\n');rc,out,err=self.invoke(v,True);self.assertEqual(rc,1,out+err);self.assertIn('out of date',err);self.assertEqual(boot.read_text(),'Sentinel\n');self.assertEqual(self.invoke(v)[0],0);self.assertIn('**Total Records**: 0',boot.read_text());self.assertEqual(self.invoke(v,True)[0],0)
if __name__=='__main__':unittest.main()
