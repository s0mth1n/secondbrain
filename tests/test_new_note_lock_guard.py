"""Queued cooperating writers must recheck destination after taking the lock."""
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
class NewNoteLockGuardTests(unittest.TestCase):
    def run_case(self,same):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);(r/'brain/notes').mkdir(parents=True);(r/'.secondbrain').mkdir();(r/'execution').symlink_to(SCRIPT.parent);(r/'.gitignore').write_text('.secondbrain/\n');(r/'INDEX.md').write_text('# Index\n\n| Note | Scope | Topic |\n|---|---|---|\n');(r/'BOOT_INDEX.md').write_text('# Boot\n');binary=r/'bin';binary.mkdir();stub=binary/'flock';stub.write_text('#!/bin/bash\nprintf ready > "$WAIT_MARKER"\nexec '+shutil.which('flock')+' "$@"\n');stub.chmod(0o755)
            env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PATH=str(binary)+os.pathsep+str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
            for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','INDEX.md','BOOT_INDEX.md','.gitignore','execution'],['commit','-qm','fixture']):subprocess.run(['git','-C',tmp,*a],env=env,check=True,capture_output=True)
            writers=[]
            try:
                with (r/'.secondbrain/write.lock').open('w') as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX)
                    for i in range(2):
                        writers.append(subprocess.Popen(['bash',str(SCRIPT),'note','fresh' if same else 'fresh'+str(i),'--title','Title'+str(i)],env=dict(env,WAIT_MARKER=str(r/('ready'+str(i)))),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True))
                    deadline=time.monotonic()+5
                    while not all((r/('ready'+str(i))).exists() for i in range(2)):
                        if time.monotonic()>deadline:self.fail('writers did not reach lock')
                        time.sleep(.01)
                    self.assertTrue(all(p.poll() is None for p in writers));fcntl.flock(lock,fcntl.LOCK_UN)
                outputs=[p.communicate(timeout=15) for p in writers];codes=[p.returncode for p in writers]
                self.assertEqual(sorted(codes),[0,1] if same else [0,0],outputs)
                if same:
                    winner=codes.index(0);loser=1-winner;text=(r/'brain/notes/fresh.md').read_text();self.assertIn('title: "Title'+str(winner)+'"',text);self.assertNotIn('Title'+str(loser),text);index=(r/'INDEX.md').read_text();self.assertIn('[[fresh|Title'+str(winner)+']]',index);self.assertNotIn('Title'+str(loser),index);self.assertIn('Already exists:',outputs[loser][1]);self.assertNotIn('Created:',outputs[loser][0]);self.assertEqual(subprocess.check_output(['git','-C',tmp,'rev-list','--count','HEAD']).strip(),b'2')
                else:
                    for i in range(2):self.assertTrue((r/('brain/notes/fresh'+str(i)+'.md')).exists());self.assertIn('[[fresh'+str(i)+'|Title'+str(i)+']]',(r/'INDEX.md').read_text())
                    self.assertEqual(subprocess.check_output(['git','-C',tmp,'rev-list','--count','HEAD']).strip(),b'3')
                self.assertEqual(subprocess.check_output(['git','-C',tmp,'status','--porcelain','--','brain','INDEX.md','BOOT_INDEX.md']),b'')
            finally:
                for p in writers:
                    if p.poll() is None:p.kill();p.communicate()
    def test_same_slug_one_winner_without_overwrite(self):self.run_case(True)
    def test_different_slugs_both_complete(self):self.run_case(False)

if __name__=='__main__':unittest.main()
