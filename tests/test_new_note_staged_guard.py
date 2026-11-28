"""Staged work appearing during the writer lock wait must remain uncommitted."""
from pathlib import Path
import fcntl
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
SCRIPT=Path(os.environ.get('NEW_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/new-note.sh')))
class NewNoteStagedGuardTests(unittest.TestCase):
    def run_case(self,mode):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);(r/'brain/notes').mkdir(parents=True);(r/'.secondbrain').mkdir();(r/'execution').symlink_to(SCRIPT.parent);(r/'.gitignore').write_text('.secondbrain/\nready\nbin/\n');index=r/'INDEX.md';index.write_text('# Index\n\n| Note | Scope | Topic |\n|---|---|---|\n');(r/'BOOT_INDEX.md').write_text('# Boot\n');user=r/'review.txt';user.write_bytes(b'ORIGINAL');b=r/'bin';b.mkdir();stub=b/'flock';stub.write_text('#!/bin/bash\nprintf ready > "$WAIT_MARKER"\nexec '+shutil.which('flock')+' "$@"\n');stub.chmod(0o755);marker=r/'ready';env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PATH=str(b)+os.pathsep+str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],WAIT_MARKER=str(marker),GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
            def git(*args):return subprocess.check_output(['git','-C',tmp,*args],env=env)
            for args in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*args)
            head=git('rev-parse','HEAD')
            if mode=='entry_removed':user.write_bytes(b'USER');git('add','review.txt')
            proc=None
            try:
                with (r/'.secondbrain/write.lock').open('w') as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX);proc=subprocess.Popen(['bash',str(SCRIPT),'note','fresh'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                    deadline=time.monotonic()+5
                    while not marker.exists():
                        if time.monotonic()>deadline:self.fail('writer not waiting')
                        time.sleep(.01)
                    if mode=='late_index':index.write_text(index.read_text()+'\nUser review\n');git('add','INDEX.md')
                    elif mode=='late_other':user.write_bytes(b'USER');git('add','review.txt')
                    elif mode=='entry_removed':git('reset','-q','HEAD','--','review.txt')
                    staged=git('ls-files','--stage');blob=git('show',':INDEX.md');fcntl.flock(lock,fcntl.LOCK_UN);out,err=proc.communicate(timeout=15)
                self.assertEqual(proc.returncode,0,out+err);self.assertTrue((r/'brain/notes/fresh.md').exists());self.assertIn('[[fresh|Fresh]]',index.read_text())
                if mode!='empty':self.assertIn('auto-commit deferred',err);self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),staged);self.assertEqual(git('show',':INDEX.md'),blob)
                else:self.assertNotIn('deferred',err);self.assertNotEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('status','--porcelain'),b'')
            finally:
                if proc is not None and proc.poll() is None:proc.kill();proc.communicate()
    def test_late_staged_index_and_unrelated_file_preserved(self):
        for mode in ('late_index','late_other'):
            with self.subTest(mode=mode):self.run_case(mode)
    def test_empty_index_commits_and_entry_time_defer_is_not_cleared(self):
        for mode in ('empty','entry_removed'):
            with self.subTest(mode=mode):self.run_case(mode)
if __name__=='__main__':unittest.main()
