"""A directory swapped outside the vault while lock-waiting must not get a note."""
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
class NewNoteContainmentGuardTests(unittest.TestCase):
    def run_case(self,outside,late):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);v=r/'vault';n=v/'brain/notes';n.mkdir(parents=True);target=r/'outside' if outside else v/'brain/actual';target.mkdir();(v/'.secondbrain').mkdir();(v/'execution').symlink_to(SCRIPT.parent);(v/'.gitignore').write_text('.secondbrain/\n');index='# Index\n\n| Note | Scope | Topic |\n|---|---|---|\n';(v/'INDEX.md').write_text(index);(v/'BOOT_INDEX.md').write_text('# Boot\n');binary=r/'bin';binary.mkdir();marker=r/'ready';stub=binary/'flock';stub.write_text('#!/bin/bash\nprintf ready > "$WAIT_MARKER"\nexec '+shutil.which('flock')+' "$@"\n');stub.chmod(0o755)
            env=dict(os.environ,SECOND_BRAIN_DIR=str(v),PATH=str(binary)+os.pathsep+str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],WAIT_MARKER=str(marker),GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
            for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):subprocess.run(['git','-C',str(v),*a],env=env,check=True,capture_output=True)
            head=subprocess.check_output(['git','-C',str(v),'rev-parse','HEAD'])
            if not late:n.rmdir();n.symlink_to(target,target_is_directory=True)
            proc=None
            try:
                with (v/'.secondbrain/write.lock').open('w') as lock:
                    if late:fcntl.flock(lock,fcntl.LOCK_EX)
                    proc=subprocess.Popen(['bash',str(SCRIPT),'note','fresh'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                    if late:
                        deadline=time.monotonic()+5
                        while not marker.exists():
                            if time.monotonic()>deadline:self.fail('writer never reached lock')
                            time.sleep(.01)
                        n.rmdir();n.symlink_to(target,target_is_directory=True);fcntl.flock(lock,fcntl.LOCK_UN)
                    out,err=proc.communicate(timeout=10)
                if outside:
                    self.assertEqual(proc.returncode,1,out+err);self.assertIn('destination escapes the vault',err);self.assertEqual(out,'');self.assertFalse((target/'fresh.md').exists());self.assertEqual((v/'INDEX.md').read_text(),index);self.assertFalse((v/'.secondbrain/vault.fts5.db').exists());self.assertEqual(subprocess.check_output(['git','-C',str(v),'rev-parse','HEAD']),head)
                else:
                    # Existing in-vault symlink semantics: note and INDEX saved,
                    # Git refuses beyond-symlink path. Do not claim success.
                    self.assertEqual(proc.returncode,128,out+err);self.assertIn('beyond a symbolic link',err);self.assertTrue((target/'fresh.md').exists());self.assertIn('[[fresh|Fresh]]',(v/'INDEX.md').read_text())
                self.assertTrue(n.is_symlink());self.assertEqual(n.resolve(),target)
            finally:
                if proc is not None and proc.poll() is None:proc.kill();proc.communicate()
    def test_outside_parent_symlink_refuses_early_and_after_wait(self):
        for late in (False,True):
            with self.subTest(late=late):self.run_case(True,late)
    def test_inside_vault_symlink_keeps_existing_partial_write_git_failure(self):
        for late in (False,True):
            with self.subTest(late=late):self.run_case(False,late)
if __name__=='__main__':unittest.main()
