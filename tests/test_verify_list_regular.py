"""Verification triage skips observed special source leaves without blocking."""
from pathlib import Path
import os
import signal
import subprocess
import tempfile
import unittest
SCRIPT=Path(os.environ.get('VERIFY_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/verify-note.sh')))
class VerifyListRegularTests(unittest.TestCase):
 def invoke(self,v):
  p=subprocess.Popen(['bash',str(SCRIPT),'--list'],env=dict(os.environ,SECOND_BRAIN_DIR=str(v)),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
  try:out,err=p.communicate(timeout=3);return p.returncode,out,err
  finally:
   if p.poll() is None:os.killpg(p.pid,signal.SIGKILL);p.communicate()
 def test_mixed_regular_and_special_sources(self):
  with tempfile.TemporaryDirectory() as d:
   v=Path(d)/'vault';n=v/'brain/notes';n.mkdir(parents=True);raw='---\nverified: []\n---\nBody\n';regular=n/'regular.md';regular.write_text(raw);outside=Path(d)/'outside';outside.write_text(raw);(n/'live.md').symlink_to(outside);(n/'verified.md').write_text('---\nverified: [human/old]\n---\nBody\n');os.mkfifo(n/'fifo.md');(n/'fifo-link.md').symlink_to(n/'fifo.md');(n/'device.md').symlink_to('/dev/null');(n/'loop.md').symlink_to('loop.md');(n/'dangling.md').symlink_to(Path(d)/'absent');(n/'directory.md').mkdir();(n/'directory-link.md').symlink_to(n/'directory.md',target_is_directory=True)
   rc,out,err=self.invoke(v);self.assertEqual(rc,2,err);self.assertIn('brain/notes/regular.md',out);self.assertIn('brain/notes/live.md',out);self.assertIn('Total: 2 unverified note(s).',out)
   for x in ('verified','fifo','fifo-link','device','loop','dangling','directory','directory-link'):self.assertNotIn(x+'.md',out)
   self.assertEqual(regular.read_text(),raw);self.assertEqual(outside.read_text(),raw);self.assertTrue((n/'fifo.md').is_fifo());self.assertFalse((Path(d)/'absent').exists());self.assertFalse((v/'.secondbrain').exists());self.assertFalse((v/'.git').exists())
 def test_all_skipped_reports_incomplete(self):
  with tempfile.TemporaryDirectory() as d:
   v=Path(d);n=v/'brain/notes';n.mkdir(parents=True);os.mkfifo(n/'fifo.md');rc,out,err=self.invoke(v);self.assertEqual(rc,2,err);self.assertNotIn('All notes in brain/ are verified!',out);self.assertIn('scan is incomplete',out);self.assertIn('Verification scan incomplete',err);self.assertNotIn('fifo.md',out);self.assertTrue((n/'fifo.md').is_fifo())
if __name__=='__main__':unittest.main()
