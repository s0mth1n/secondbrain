"""Existing destination entries are not safe creation targets, even dangling links."""
from pathlib import Path
import fcntl
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
SCRIPT=Path(os.environ.get('NEW_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/new-note.sh')))
class NewNoteDestinationGuardTests(unittest.TestCase):
    def run_case(self,kind,late):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);v=r/'vault';n=v/'brain/notes';n.mkdir(parents=True);(v/'execution').symlink_to(SCRIPT.parent);(v/'.secondbrain').mkdir();(v/'INDEX.md').write_text('# Index\n');(v/'BOOT_INDEX.md').write_text('# Boot\n');p=n/'fresh.md';outside=r/'outside.md';binary=r/'bin';binary.mkdir();marker=r/'ready';stub=binary/'flock';stub.write_text('#!/bin/bash\nprintf ready > "$WAIT_MARKER"\nexec '+shutil.which('flock')+' "$@"\n');stub.chmod(0o755)
            def create():
                if kind=='dangling':p.symlink_to(outside)
                elif kind=='filelink':outside.write_bytes(b'PRIVATE');p.symlink_to(outside)
                elif kind=='dirlink':outside.mkdir();p.symlink_to(outside,target_is_directory=True)
                elif kind=='directory':p.mkdir();(p/'keep').write_bytes(b'KEEP')
                elif kind=='file':p.write_bytes(b'CURATED')
                else:os.mkfifo(p)
            if not late:create()
            env=dict(os.environ,SECOND_BRAIN_DIR=str(v),PATH=str(binary)+os.pathsep+str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],WAIT_MARKER=str(marker),GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
            subprocess.run(['git','init','-q',str(v)],env=env,check=True,capture_output=True)
            proc=None
            try:
                with (v/'.secondbrain/write.lock').open('w') as lock:
                    if late:fcntl.flock(lock,fcntl.LOCK_EX)
                    proc=subprocess.Popen(['bash',str(SCRIPT),'note','fresh'],env=env,start_new_session=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                    if late:
                        deadline=time.monotonic()+5
                        while not marker.exists():
                            if time.monotonic()>deadline:self.fail('writer never reached lock')
                            time.sleep(.01)
                        create();self.assertIsNone(proc.poll());fcntl.flock(lock,fcntl.LOCK_UN)
                    before=p.lstat();out,err=proc.communicate(timeout=3)
                self.assertEqual(proc.returncode,1,out+err);self.assertIn('Already exists:',err);self.assertEqual(out,'');after=p.lstat();self.assertEqual((after.st_ino,after.st_mode),(before.st_ino,before.st_mode));self.assertEqual((v/'INDEX.md').read_bytes(),b'# Index\n');self.assertFalse((v/'.secondbrain/vault.fts5.db').exists())
                if kind=='dangling':self.assertFalse(outside.exists());self.assertTrue(p.is_symlink())
                elif kind=='filelink':self.assertEqual(outside.read_bytes(),b'PRIVATE')
                elif kind=='file':self.assertEqual(p.read_bytes(),b'CURATED')
                elif kind=='directory':self.assertEqual((p/'keep').read_bytes(),b'KEEP')
                elif kind=='fifo':self.assertTrue(stat.S_ISFIFO(after.st_mode))
            finally:
                if proc is not None and proc.poll() is None:os.killpg(proc.pid,signal.SIGKILL);proc.communicate()
    def test_existing_entries_refuse_without_following_or_blocking(self):
        for kind in ('dangling','filelink','dirlink','directory','file','fifo'):
            with self.subTest(kind=kind):self.run_case(kind,False)
    def test_entries_created_during_lock_wait_also_refuse(self):
        for kind in ('dangling','dirlink','directory','fifo'):
            with self.subTest(kind=kind):self.run_case(kind,True)
if __name__=='__main__':unittest.main()
