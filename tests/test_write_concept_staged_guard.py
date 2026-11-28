"""Concept auto-commit cannot consume observed user-staged work."""
from pathlib import Path
import fcntl
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
SCRIPT=Path(os.environ.get('WRITE_CONCEPT_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/write_concept.sh')))
class WriteConceptStagedGuardTests(unittest.TestCase):
 def test_entry_and_late_staging_defers_without_index_changes(self):
  for mode in ('entry_other','entry_boot','late_other','late_boot','entry_removed','postcheck_other','empty'):
   with self.subTest(mode=mode),tempfile.TemporaryDirectory() as tmp:
    r=Path(tmp);v=r/'secondbrain';(v/'brain/notes').mkdir(parents=True);(v/'.secondbrain').mkdir();(v/'execution').symlink_to(SCRIPT.parent);(v/'INDEX.md').write_text('# Index\n');boot=v/'BOOT_INDEX.md';boot.write_text('# Boot\n');(v/'.gitignore').write_text('.secondbrain/\n');user=v/'review.txt';user.write_text('ORIGINAL\n');source=r/'input';source.write_text('---\ntype: Concept\nwiki_key: fresh\ntruth_state: current\nlinks: []\n---\nExact body\n');b=r/'bin';b.mkdir();marker=r/'ready';stub=b/'flock';stub.write_text('#!/bin/bash\nprintf ready > "$WAIT_MARKER"\nexec '+shutil.which('flock')+' "$@"\n');stub.chmod(0o755);env=dict(os.environ,HOME=tmp,SECOND_BRAIN_DIR=str(v),WAIT_MARKER=str(marker),PATH=str(b)+os.pathsep+str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
    def git(*a):return subprocess.check_output(['git','-C',str(v),*a],env=env)
    for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*a)
    head=git('rev-parse','HEAD')
    if mode=='postcheck_other':
     user.write_text('LATE USER STAGED\n');g=b/'git';g.write_text('#!/bin/bash\nif [[ ${INJECT_STAGE:-} == 1 && \" $* \" == *\" add \"* ]]; then\n  '+shutil.which('git')+' -C \"$INJECT_VAULT\" add -- review.txt\nfi\nexec '+shutil.which('git')+' \"$@\"\n');g.chmod(0o755);env['INJECT_STAGE']='1';env['INJECT_VAULT']=str(v)
    if mode.startswith('entry'):
     p=boot if mode=='entry_boot' else user;p.write_text('USER STAGED\n');git('add',str(p))
    proc=None
    try:
     with (v/'.secondbrain/write.lock').open('w') as lock:
      fcntl.flock(lock,fcntl.LOCK_EX);proc=subprocess.Popen(['bash',str(SCRIPT),str(v/'brain/notes/fresh.md'),str(source)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);end=time.monotonic()+5
      while not marker.exists():
       if time.monotonic()>end or proc.poll() is not None:self.fail('writer not waiting')
       time.sleep(.01)
      if mode.startswith('late'):
       p=boot if mode=='late_boot' else user;p.write_text('USER STAGED\n');git('add',str(p))
      elif mode=='entry_removed':git('reset','-q','HEAD','--','review.txt')
      stage=git('ls-files','--stage');blob=git('show',':BOOT_INDEX.md');fcntl.flock(lock,fcntl.LOCK_UN);out,err=proc.communicate(timeout=15)
     self.assertEqual(proc.returncode,0,out+err);self.assertIn('Exact body',(v/'brain/notes/fresh.md').read_text());self.assertTrue((v/'.secondbrain/vault.fts5.db').exists());self.assertTrue((v/'.work/todo.jsonl').exists())
     if mode not in ('empty','postcheck_other'):self.assertIn('auto-commit deferred',err);self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),stage);self.assertEqual(git('show',':BOOT_INDEX.md'),blob)
     elif mode=='postcheck_other':self.assertNotIn('deferred',err);self.assertNotEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('show','HEAD:review.txt'),b'ORIGINAL\n');self.assertEqual(git('diff','--cached','--name-only'),b'review.txt\n');self.assertEqual(git('show',':review.txt'),b'LATE USER STAGED\n')
     else:self.assertNotIn('deferred',err);self.assertNotEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('status','--porcelain'),b'')
    finally:
     if proc is not None and proc.poll() is None:proc.kill();proc.communicate()
if __name__=='__main__':unittest.main()
